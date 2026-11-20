import anyio
from typing import Literal
from pydantic import BaseModel
from fastapi import APIRouter, Depends, Query, Request, Response, HTTPException
from sqlalchemy.orm import Session

from backend.api_routers.api_common import utc_timestamp
from backend.api_routers.dependencies_api import require_session
from backend.simulation.simulation import CityInput
from backend.utils.database import get_db
from backend.utils.logging_utils import get_logger
from backend.services.city_maps import selected_city_map
from backend.services.simulation_inputs import select_random_inputs
from backend.services.simulation_media import SimulationMediaCreator
from backend.services.simulation_runs import (
    calculate_city_metrics,
    get_profile_simulation_run,
    list_profile_simulation_runs,
    run_and_save_city_simulation,
)
from backend.utils.media_generation import ImageGenerationError


router = APIRouter()
logger = get_logger("backend.api.simulation_media")

IMAGE_GENERATION_FAILURE_DETAIL = "Unable to generate simulation media"


class SimulationMediaGenerationRequest(BaseModel):
    language_code: Literal["en", "vi"] = "en"


@router.post("/api/simulation/metrics")
def metrics(city: CityInput, request: Request, db: Session = Depends(get_db)):
    """Calculate current city metrics without starting a run."""
    city_map, grid = selected_city_map(request, db)
    if city.city_map_id != (city_map.id if city_map else None):
        raise HTTPException(422, "Simulation does not match the selected city map")
    return calculate_city_metrics(db, city, grid)


@router.post("/api/simulation/run")
def simulation(city: CityInput, request: Request, response: Response, db: Session = Depends(get_db)):
    """Run the city simulation and persist its result."""
    city_map, grid = selected_city_map(request, db)
    if city.city_map_id != (city_map.id if city_map else None):
        raise HTTPException(422, "Simulation does not match the selected city map")
    session = require_session(request, db)
    run = run_and_save_city_simulation(
        db,
        city,
        grid,
        profile_id=session.profile_id,
        city_map_id=city_map.id if city_map else None,
        input_provider=select_random_inputs,
    )
    response.headers["Cache-Control"] = "no-store"
    return {"run_id": run.id, "created_at": utc_timestamp(run.created_at), **run.result}


@router.get("/api/simulation/runs")
def simulation_runs(request: Request, response: Response, page: int = Query(default=1, ge=1, le=1000000),
                    db: Session = Depends(get_db)):
    """Return the current profile's paginated simulation history."""
    session = require_session(request, db)
    city_map, _ = selected_city_map(request, db)
    map_id = city_map.id if city_map else None
    page_size = 10
    total, runs = list_profile_simulation_runs(
        db,
        profile_id=session.profile_id,
        city_map_id=map_id,
        page=page,
        page_size=page_size,
    )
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
    run = get_profile_simulation_run(
        db,
        run_id=run_id,
        profile_id=session.profile_id,
        city_map_id=city_map.id if city_map else None,
    )
    if run is None:
        raise HTTPException(404, "Simulation run not found")
    response.headers["Cache-Control"] = "no-store"
    return {"id": run.id, "created_at": utc_timestamp(run.created_at), "city_input": run.city_input, **run.result}


@router.post("/api/simulation/runs/{run_id}/media/generate")
async def generate_simulation_media(
    run_id: str,
    request: Request,
    response: Response,
    body: SimulationMediaGenerationRequest | None = None,
    db: Session = Depends(get_db),
):
    """Generate and persist a visual projection for one owned run."""
    session = require_session(request, db)
    city_map, _ = selected_city_map(request, db)
    run = get_profile_simulation_run(
        db,
        run_id=run_id,
        profile_id=session.profile_id,
        city_map_id=city_map.id if city_map else None,
    )
    if run is None:
        raise HTTPException(404, "Simulation run not found")

    try:
        language_code = body.language_code if body is not None else "en"
        creator = SimulationMediaCreator(language_code=language_code)
        existing_media = creator.existing_media(run)
        if existing_media is not None:
            response.headers["Cache-Control"] = "no-store"
            return existing_media

        artifact = await anyio.to_thread.run_sync(
            creator.generate,
            run,
        )
        db.refresh(run)
        concurrent_media = creator.existing_media(run)
        if concurrent_media is not None:
            return concurrent_media
        media = creator.persist(db, run, artifact)
    except ImageGenerationError as error:
        logger.exception(
            "Simulation media generation failed for run=%s: %s",
            run_id,
            error,
        )
        raise HTTPException(502, IMAGE_GENERATION_FAILURE_DETAIL) from error
    except Exception as error:
        logger.exception(
            "Unexpected simulation media generation failure for run=%s "
            "(error=%s: %s)",
            run_id,
            type(error).__name__,
            error,
        )
        raise HTTPException(502, IMAGE_GENERATION_FAILURE_DETAIL) from error
    response.headers["Cache-Control"] = "no-store"
    return media
