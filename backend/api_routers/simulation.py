from fastapi import APIRouter, Depends, Query, Request, Response, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.api_routers.common import utc_timestamp
from backend.api_routers.dependencies import ensure_session, require_session
from backend.game_agents.simulation import CityInput, CitySimulation
from backend.utils.database import get_db
from backend.models.simulation_run import SimulationRun
from backend.services.city_maps import selected_city_map
from backend.services.simulation_inputs import select_random_inputs, snapshot_inputs


router = APIRouter()


@router.post("/api/simulation/metrics")
def metrics(city: CityInput, request: Request, db: Session = Depends(get_db)):
    """Calculate current city metrics without starting a run."""
    city_map, grid = selected_city_map(request, db)
    if city.city_map_id != (city_map.id if city_map else None):
        raise HTTPException(422, "Simulation does not match the selected city map")
    return CitySimulation(db, city, grid).metrics()


@router.post("/api/simulation/run")
def simulation(city: CityInput, request: Request, response: Response, db: Session = Depends(get_db)):
    """Run the city simulation and persist its result."""
    city_map, grid = selected_city_map(request, db)
    if city.city_map_id != (city_map.id if city_map else None):
        raise HTTPException(422, "Simulation does not match the selected city map")
    engine = CitySimulation(db, city, grid, input_provider=select_random_inputs)
    timeline = engine.timeline()
    result = {"rule_id": engine.rule.id, "rule_version": engine.rule.version,
              "initial_metrics": engine.metrics(), "timeline": timeline, "summary": engine.summary(timeline),
              "inputs": snapshot_inputs(engine.inputs, engine.rule),
              "forecast": {"model_id": engine.forecaster.model_id, "sha256": engine.forecaster.sha256,
                           "data_kind": "synthetic", "steps": engine.forecasts} if engine.forecaster else None}
    session = ensure_session(request, response, db)
    run = SimulationRun(profile_id=session.profile_id, city_map_id=city_map.id if city_map else None,
                        rule_id=engine.rule.id,
                        rule_version=engine.rule.version, city_input=city.model_dump(), result=result)
    db.add(run)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"run_id": run.id, "created_at": utc_timestamp(run.created_at), **result}


@router.get("/api/simulation/runs")
def simulation_runs(request: Request, response: Response, page: int = Query(default=1, ge=1, le=1000000),
                    db: Session = Depends(get_db)):
    """Return the current profile's paginated simulation history."""
    session = require_session(request, db)
    city_map, _ = selected_city_map(request, db)
    map_id = city_map.id if city_map else None
    page_size = 10
    total = db.scalar(select(func.count()).select_from(SimulationRun).where(
        SimulationRun.profile_id == session.profile_id, SimulationRun.city_map_id == map_id
    ))
    runs = db.scalars(select(SimulationRun).where(SimulationRun.profile_id == session.profile_id,
                                                 SimulationRun.city_map_id == map_id)
                      .order_by(SimulationRun.created_at.desc(), SimulationRun.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    response.headers["Cache-Control"] = "no-store"
    return {"page": page, "page_size": page_size, "total": total,
            "items": [{"id": run.id, "created_at": utc_timestamp(run.created_at), "rule_id": run.rule_id,
                       "rule_version": run.rule_version, "summary": run.result["summary"],
                       "final": run.result["timeline"][-1]} for run in runs]}


@router.get("/api/simulation/runs/{run_id}")
def simulation_run_detail(run_id: str, request: Request, response: Response, db: Session = Depends(get_db)):
    """Return one simulation run owned by the current profile."""
    session = require_session(request, db)
    city_map, _ = selected_city_map(request, db)
    run = db.scalar(select(SimulationRun).where(SimulationRun.id == run_id,
                                                SimulationRun.profile_id == session.profile_id,
                                                SimulationRun.city_map_id == (city_map.id if city_map else None)))
    if run is None:
        raise HTTPException(404, "Simulation run not found")
    response.headers["Cache-Control"] = "no-store"
    return {"id": run.id, "created_at": utc_timestamp(run.created_at), "city_input": run.city_input, **run.result}
