import calendar
from functools import partial
import hashlib
import os
from dataclasses import dataclass
from datetime import timezone
from email.utils import formatdate, parsedate_to_datetime
from pathlib import Path
from threading import Lock

import anyio
from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import Headers
from starlette.staticfiles import NotModifiedResponse
from starlette.types import Scope

from backend.config import config
from backend.api_routers.api_common import DEV_MODE, PUBLIC, ROOT


@dataclass(frozen=True)
class CachedAsset:
    """A stable snapshot of a static file."""

    content: bytes
    stat: os.stat_result
    etag: str


class CachedStaticFiles(StaticFiles):
    """Serve static files from memory with browser revalidation when enabled."""

    def __init__(self, *, directory: str | os.PathLike[str], cache_enabled: bool, html: bool = True):
        super().__init__(directory=directory, html=html)
        self.cache_enabled = cache_enabled
        self._assets: dict[Path, CachedAsset] = {}
        self._lock = Lock()

    @staticmethod
    def _identity(stat: os.stat_result) -> tuple[int, int, int, int, int]:
        return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns

    def read_asset(self, path: Path, *, force_refresh: bool = False) -> CachedAsset:
        """Return a cached file, refreshing it when filesystem metadata changes."""
        with self._lock:
            for _ in range(3):
                before = path.stat()
                existing = self._assets.get(path)
                if existing and not force_refresh and self._identity(existing.stat) == self._identity(before):
                    return existing
                content = path.read_bytes()
                after = path.stat()
                if self._identity(before) == self._identity(after) and len(content) == after.st_size:
                    asset = CachedAsset(content, after, f'"{hashlib.sha256(content).hexdigest()}"')
                    self._assets[path] = asset
                    return asset
            raise RuntimeError(f"Static asset changed repeatedly while being read: {path}")

    def file_response(
        self, full_path: str | os.PathLike[str], stat_result: os.stat_result,
        scope: Scope, status_code: int = 200,
    ) -> Response:
        """Defer conditional requests until the content-based ETag is known."""
        if not self.cache_enabled:
            return super().file_response(full_path, stat_result, scope, status_code)
        return FileResponse(full_path, status_code=status_code, stat_result=stat_result)

    def not_modified(self, headers: Headers, request_headers: Headers, modified_ns: int) -> bool:
        """Check validators without hiding changes within one HTTP-date second."""
        if request_headers.get("if-none-match"):
            return self.is_not_modified(headers, request_headers)
        if_modified_since = request_headers.get("if-modified-since")
        if not if_modified_since:
            return False
        try:
            modified_since = parsedate_to_datetime(if_modified_since)
            if modified_since.tzinfo is None:
                modified_since = modified_since.replace(tzinfo=timezone.utc)
            return calendar.timegm(modified_since.utctimetuple()) * 1_000_000_000 >= modified_ns
        except (TypeError, ValueError, OverflowError):
            return False

    def memory_response(self, content: bytes, headers: dict[str, str], scope: Scope, modified_ns: int) -> Response:
        """Return an in-memory representation or a conditional 304 response."""
        headers["cache-control"] = "public, max-age=0, must-revalidate"
        if "etag" not in headers:
            headers["etag"] = f'"{hashlib.sha256(content).hexdigest()}"'
        headers["content-length"] = str(len(content))
        if self.not_modified(Headers(headers=headers), Headers(scope=scope), modified_ns):
            return NotModifiedResponse(Headers(headers=headers))
        response = Response(content=content, headers=headers)
        if scope["method"] == "HEAD":
            response.body = b""
        return response

    async def get_response(self, path: str, scope: Scope) -> Response:
        """Apply the memory cache only after normal static-path validation."""
        if not self.cache_enabled:
            return await super().get_response(path, scope)
        if scope["method"] not in {"GET", "HEAD"}:
            return Response(status_code=405)

        full_path, stat_result = self.lookup_path(path)
        if not full_path or stat_result is None or not os.path.isfile(full_path):
            return await super().get_response(path, scope)

        asset = await anyio.to_thread.run_sync(self.read_asset, Path(full_path))
        request_headers = Headers(scope=scope)
        if request_headers.get("if-none-match") or request_headers.get("if-modified-since"):
            asset = await anyio.to_thread.run_sync(
                partial(self.read_asset, Path(full_path), force_refresh=True)
            )
        file_response = FileResponse(full_path, stat_result=asset.stat)
        headers = dict(file_response.headers)
        headers["etag"] = asset.etag
        headers["cache-control"] = "public, max-age=0, must-revalidate"
        if "range" in request_headers:
            if self.not_modified(Headers(headers=headers), request_headers, asset.stat.st_mtime_ns):
                return NotModifiedResponse(Headers(headers=headers))
            file_response.headers["etag"] = asset.etag
            file_response.headers["cache-control"] = headers["cache-control"]
            return file_response
        return self.memory_response(asset.content, headers, scope, asset.stat.st_mtime_ns)


router = APIRouter()
static_files = CachedStaticFiles(directory=PUBLIC, html=True, cache_enabled=config.cache_static_assets)
media_static_files = StaticFiles(directory=PUBLIC / "media")
media_asset_static_files = StaticFiles(directory=PUBLIC / "media-assets")


@router.get("/favicon.ico", include_in_schema=False)
async def favicon_ico() -> RedirectResponse:
    """Alias the conventional favicon path to the project's SVG icon."""
    return RedirectResponse(url="/favicon.svg")


@router.api_route("/", methods=["GET", "HEAD"], response_class=HTMLResponse, include_in_schema=False)
async def frontend_index(request: Request):
    """Serve the frontend, adding a development cache version when enabled."""
    if not DEV_MODE:
        if static_files.cache_enabled:
            return await static_files.get_response("index.html", request.scope)
        return FileResponse(PUBLIC / "index.html")
    index_path = PUBLIC / "index.html"
    if not static_files.cache_enabled:
        index = await anyio.to_thread.run_sync(index_path.read_text, "utf-8")
        cache_version = (await anyio.to_thread.run_sync((PUBLIC / "app.js").stat)).st_mtime_ns
        index = index.replace('src="app.js"', f'src="app.js?v={cache_version}"')
        response = HTMLResponse(index, headers={"Cache-Control": "no-store"})
        if request.method == "HEAD":
            response.body = b""
        return response
    asset = await anyio.to_thread.run_sync(static_files.read_asset, index_path)
    script_stat = await anyio.to_thread.run_sync((PUBLIC / "app.js").stat)
    index = asset.content.replace(b'src="app.js"', f'src="app.js?v={script_stat.st_mtime_ns}"'.encode())
    return static_files.memory_response(index, {
        "content-type": "text/html; charset=utf-8",
        "last-modified": formatdate(max(asset.stat.st_mtime, script_stat.st_mtime), usegmt=True),
    }, request.scope, max(asset.stat.st_mtime_ns, script_stat.st_mtime_ns))


@router.get("/admin", response_class=HTMLResponse, include_in_schema=False)
async def admin_page(request: Request):
    """Serve the administration workspace shell."""
    admin_path = PUBLIC / "admin.html"
    if static_files.cache_enabled:
        return await static_files.get_response("admin.html", request.scope)
    if not DEV_MODE:
        return FileResponse(admin_path)
    admin = await anyio.to_thread.run_sync(admin_path.read_text, "utf-8")
    admin_version = (await anyio.to_thread.run_sync((PUBLIC / "admin.js").stat)).st_mtime_ns
    admin = admin.replace('src="admin.js"', f'src="admin.js?v={admin_version}"')
    response = HTMLResponse(admin, headers={"Cache-Control": "no-store"})
    if request.method == "HEAD":
        response.body = b""
    return response
