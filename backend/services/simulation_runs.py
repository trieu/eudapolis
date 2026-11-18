"""Application services for city simulation runs and history."""

from collections.abc import Callable
from typing import Any
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.simulation.simulation import (
    CORE_BUILDINGS, GRID_CELL_SIZE, GRID_HEIGHT, GRID_WIDTH, RIVER, CityInput, CitySimulation,
)
from backend.models.city_map import CityMap
from backend.models.city_map_progress import CityMapProgress
from backend.models.simulation_run import SimulationRun
from backend.models.user_profile import UserProfile
from backend.services.city_maps import CityMapGrid
from backend.services.simulation_inputs import SimulationInputs, select_random_inputs, snapshot_inputs
from backend.services.world_state_builder import WorldStateBuilder
from backend.services.world_baseline import seed_world_baseline

SimulationInputProvider = Callable[[Session], SimulationInputs]


def _saved_city_input(
    db: Session,
    *,
    profile_id: str,
    city_map_id: str | None,
    rule_id: int | None,
) -> tuple[CityInput, int]:
    if city_map_id is None:
        row = db.execute(select(
            UserProfile.game_state, UserProfile.game_state_revision,
        ).where(UserProfile.id == profile_id)).one_or_none()
    else:
        row = db.execute(select(
            CityMapProgress.state, CityMapProgress.revision,
        ).where(
            CityMapProgress.profile_id == profile_id,
            CityMapProgress.city_map_id == city_map_id,
        )).one_or_none()
    if row is None or row[0] is None:
        raise HTTPException(409, "Save your city before running a simulation")
    state, revision = row
    if (
        not isinstance(state, dict)
        or state.get("cityMapId") != city_map_id
        or "placements" not in state
        or "mastery" not in state
    ):
        raise HTTPException(503, "Saved city state is invalid for this map")
    try:
        city = CityInput.model_validate({
            "city_map_id": city_map_id,
            "rule_id": rule_id,
            "placements": state["placements"],
            "mastery": state["mastery"],
            "lesson_path": state.get("lessonPath", []),
        })
    except ValidationError as error:
        raise HTTPException(503, "Saved city state is invalid for simulation") from error
    return city, revision


def _city_context(
    engine: CitySimulation,
    *,
    city_map: CityMap | None,
    grid: CityMapGrid | None,
    revision: int,
) -> dict:
    if city_map is not None:
        if (
            engine.geography is None
            or engine.base_demographics is None
            or engine.city_annual_rates is None
        ):
            raise RuntimeError("Mapped simulation context is incomplete")
        map_snapshot = {
            "id": city_map.id,
            "name": city_map.name,
            "metadata": city_map.metadata_json,
            "geography": engine.geography.model_dump(),
            "popular_weather_conditions": engine.popular_weather_conditions,
            "base_demographics": engine.base_demographics.model_dump(),
            "annual_rates": engine.city_annual_rates.model_dump(),
            "housing_thresholds": engine.housing_thresholds.model_dump(),
        }
    else:
        map_snapshot = {"id": None, "name": None, "metadata": {"grid": {
            "width": GRID_WIDTH, "height": GRID_HEIGHT, "cell_size": GRID_CELL_SIZE,
            "river": list(RIVER), "natural_areas": [],
        }}}
    if city_map is not None and grid is not None:
        map_snapshot["metadata"] = {
            **city_map.metadata_json,
            "grid": grid.model_dump(),
        }
    world_state_context = getattr(engine, "world_model_context", None)
    world_model_summary = None
    if world_state_context is not None:
        world_state = world_state_context.world_state
        world_model_summary = {
            "world_state_id": world_state.id if world_state is not None else None,
            "world_state_year": (
                world_state.simulation_year if world_state is not None else None
            ),
            "world_state_revision": (
                world_state.revision if world_state is not None else None
            ),
            "active_relationship_count": len(
                world_state_context.active_relationships
            ),
            "scheduled_event_count": len(
                world_state_context.scheduled_events
            ),
        }
    return {
        "game_state_revision": revision,
        "initial_resilience": engine.initial_resilience,
        "world_model": world_model_summary,
        "map": map_snapshot,
        "rule": {
            "id": engine.rule.id,
            "version": engine.rule.version,
            "engine_type": engine.rule.engine_type,
            "hyperparameters": engine.rule.hyperparameters,
            "infrastructure_penalties": engine.metrics_calculator.infrastructure.penalties,
        },
        "buildings": {
            key: {
                "impact_scores": engine.buildings[key].impact_scores,
                "metadata": engine.buildings[key].metadata_json,
            }
            for key in sorted(engine.counts)
        },
        "metric_reference_buildings": {
            key: {
                "impact_scores": engine.buildings[key].impact_scores,
                "metadata": engine.buildings[key].metadata_json,
            }
            for key in sorted(CORE_BUILDINGS)
        },
        "lessons": {
            key: {"impact_scores": engine.lessons[key].impact_scores}
            for key in sorted(engine.city.mastery)
        },
    }


def calculate_city_metrics(
    db: Session,
    city: CityInput,
    grid: CityMapGrid | None,
) -> dict[str, Any]:
    """Calculate the current city metrics without persisting a simulation run."""
    return CitySimulation(
        db,
        city,
        grid,
        load_world_model=False,
    ).metrics()


def run_and_save_city_simulation(
    db: Session,
    city: CityInput,
    grid: CityMapGrid | None,
    *,
    profile_id: str,
    city_map_id: str | None,
    input_provider: SimulationInputProvider = select_random_inputs,
) -> SimulationRun:
    """Run a city simulation and persist its result and input snapshot."""
    try:
        run = _build_city_simulation_run(
            db, city, grid, profile_id=profile_id, city_map_id=city_map_id,
            input_provider=input_provider,
        )
        db.commit()
        return run
    except Exception:
        db.rollback()
        raise


def _build_city_simulation_run(
    db: Session,
    city: CityInput,
    grid: CityMapGrid | None,
    *,
    profile_id: str,
    city_map_id: str | None,
    input_provider: SimulationInputProvider,
) -> SimulationRun:
    """Build a simulation run and its World Model records in one transaction."""
    city, revision = _saved_city_input(
        db, profile_id=profile_id, city_map_id=city_map_id, rule_id=city.rule_id,
    )
    city_map = db.get(CityMap, city_map_id) if city_map_id else None
    if city_map_id is not None and (city_map is None or grid is None):
        raise HTTPException(503, "City map is unavailable for simulation")
    if city_map is not None:
        seed_world_baseline(db, city_map)
    engine = CitySimulation(
        db,
        city,
        grid,
        input_provider=input_provider,
        profile_id=profile_id,
    )
    initial_metrics = engine.metrics()
    timeline = engine.timeline()
    result = {
        "rule_id": engine.rule.id,
        "rule_version": engine.rule.version,
        "initial_metrics": initial_metrics,
        "timeline": timeline,
        "annual_history": engine.annual_history,
        "summary": engine.summary(timeline),
        "city_context": _city_context(engine, city_map=city_map, grid=grid, revision=revision),
        "historical_events": engine.historical_events,
        "inputs": snapshot_inputs(
            engine.inputs, engine.rule, baseline_economics=engine.baseline_economics,
            weather_profiles=engine.weather_profiles,
            weather_years=engine.weather_years,
            weather_plan=engine.weather_plan,
            weather_catalog=engine.weather_catalog,
            scenario_plan=engine.scenario_plan,
            weather_event_plan=engine.weather_event_plan,
            weather_disaster_probability=engine.weather_disaster_probability,
        ),
        "forecast": {
            "model_id": engine.forecaster.model_id,
            "sha256": engine.forecaster.sha256,
            "data_kind": "synthetic",
            "steps": engine.forecasts,
        } if engine.forecaster else None,
    }
    run = SimulationRun(
        id=str(uuid4()),
        profile_id=profile_id,
        city_map_id=city_map_id,
        rule_id=engine.rule.id,
        rule_version=engine.rule.version,
        city_input=city.model_dump(),
        result=result,
    )
    db.add(run)
    db.flush()
    if city_map is not None:
        world_model = WorldStateBuilder(db).persist_simulation_run(
            city_map=city_map,
            profile_id=profile_id,
            simulation_run_id=run.id,
            city=city,
            engine=engine,
            initial_metrics=initial_metrics,
            timeline=timeline,
            annual_history=engine.annual_history,
            simulation_inputs=result["inputs"],
            simulation_context=result["city_context"],
        )
        run.result = {**result, "world_model": world_model}
    return run


def list_profile_simulation_runs(
    db: Session,
    *,
    profile_id: str,
    city_map_id: str | None,
    page: int,
    page_size: int,
) -> tuple[int, list[SimulationRun]]:
    """Return one stable page of a profile's runs for the selected city map."""
    if page < 1 or page_size < 1:
        raise ValueError("Simulation history pagination must be positive")

    criteria = (
        SimulationRun.profile_id == profile_id,
        SimulationRun.city_map_id == city_map_id,
    )
    total = db.scalar(select(func.count()).select_from(SimulationRun).where(*criteria))
    if total is None:
        raise RuntimeError("Simulation history count returned no result")

    runs = db.scalars(
        select(SimulationRun)
        .where(*criteria)
        .order_by(SimulationRun.created_at.desc(), SimulationRun.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return total, list(runs)


def get_profile_simulation_run(
    db: Session,
    *,
    run_id: str,
    profile_id: str,
    city_map_id: str | None,
) -> SimulationRun | None:
    """Find a run only when it belongs to the profile and selected city map."""
    return db.scalar(
        select(SimulationRun).where(
            SimulationRun.id == run_id,
            SimulationRun.profile_id == profile_id,
            SimulationRun.city_map_id == city_map_id,
        )
    )
