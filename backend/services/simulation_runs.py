"""Application services for city simulation runs and history."""

from collections.abc import Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.game_agents.simulation import CityInput, CitySimulation
from backend.models.simulation_run import SimulationRun
from backend.services.city_maps import CityMapGrid
from backend.services.simulation_inputs import SimulationInputs, select_random_inputs, snapshot_inputs

SimulationInputProvider = Callable[[Session], SimulationInputs]


def calculate_city_metrics(
    db: Session,
    city: CityInput,
    grid: CityMapGrid | None,
) -> dict[str, int]:
    """Calculate the current city metrics without persisting a simulation run."""
    return CitySimulation(db, city, grid).metrics()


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
    engine = CitySimulation(db, city, grid, input_provider=input_provider)
    timeline = engine.timeline()
    result = {
        "rule_id": engine.rule.id,
        "rule_version": engine.rule.version,
        "initial_metrics": engine.metrics(),
        "timeline": timeline,
        "summary": engine.summary(timeline),
        "historical_events": engine.historical_events,
        "inputs": snapshot_inputs(engine.inputs, engine.rule),
        "forecast": {
            "model_id": engine.forecaster.model_id,
            "sha256": engine.forecaster.sha256,
            "data_kind": "synthetic",
            "steps": engine.forecasts,
        } if engine.forecaster else None,
    }
    run = SimulationRun(
        profile_id=profile_id,
        city_map_id=city_map_id,
        rule_id=engine.rule.id,
        rule_version=engine.rule.version,
        city_input=city.model_dump(),
        result=result,
    )
    db.add(run)
    db.commit()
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
    total = db.scalar(
        select(func.count()).select_from(SimulationRun).where(*criteria)
    )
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
