from fastapi import APIRouter
from fastapi.responses import FileResponse, HTMLResponse

from backend.api_routers.common import DEV_MODE, PUBLIC


router = APIRouter()


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def frontend_index():
    """Serve the frontend, adding a development cache version when enabled."""
    if not DEV_MODE:
        return FileResponse(PUBLIC / "index.html")
    index = (PUBLIC / "index.html").read_text(encoding="utf-8")
    cache_version = (PUBLIC / "app.js").stat().st_mtime_ns
    index = index.replace('src="app.js"', f'src="app.js?v={cache_version}"')
    return HTMLResponse(index, headers={"Cache-Control": "no-store"})
