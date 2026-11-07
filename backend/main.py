from contextlib import asynccontextmanager

from fastapi import FastAPI
from google.oauth2 import id_token

from backend.api_routers import auth, content, frontend, game_state, simulation, system
from backend.api_routers.common import GOOGLE_CLIENT_ID
from backend.utils.database import engine
from backend.models.base import Base
from backend.utils.redis_utils import _auth_attempts


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize shared database metadata for the application lifetime."""
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Eudapolis API", lifespan=lifespan)
app.include_router(content.router)
app.include_router(simulation.router)
app.include_router(game_state.router)
app.include_router(auth.router)
app.include_router(system.router)
app.include_router(frontend.router)
app.mount("/media", frontend.media_static_files, name="media")
app.mount("/", frontend.static_files, name="frontend")
