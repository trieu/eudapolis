from contextlib import asynccontextmanager
import os

from fastapi import FastAPI
from google.oauth2 import id_token

from backend.config import DOTENV_PATH, ENV_FILE_LOADED
from backend.api_routers import (
    auth_api,
    content_api,
    frontend_api,
    game_state_api,
    leaderboard_api,
    script_tag_api,
    simulation_api,
    system_api,
)
from backend.api_routers.api_common import GOOGLE_CLIENT_ID
from backend.utils.database import engine
from backend.models.base import Base
from backend.utils.redis_utils import _auth_attempts


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize shared database metadata for the application lifetime."""
    if not ENV_FILE_LOADED and not os.getenv("DATABASE_URL"):
        raise RuntimeError(
            f"Missing environment configuration: {DOTENV_PATH} "
            "or DATABASE_URL must be set."
        )
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Eudapolis API", lifespan=lifespan)
app.include_router(content_api.router)
app.include_router(simulation_api.router)
app.include_router(game_state_api.router)
app.include_router(auth_api.router)
app.include_router(leaderboard_api.router)
app.include_router(script_tag_api.router)
app.include_router(system_api.router)
app.include_router(frontend_api.router)
app.mount("/media", frontend_api.media_static_files, name="media")
app.mount("/media-assets", frontend_api.media_asset_static_files, name="media-assets")
app.mount("/", frontend_api.static_files, name="frontend")
