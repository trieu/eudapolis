"""Verify static memory caching, browser revalidation, and compatibility."""

import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi import FastAPI, Response
from fastapi.testclient import TestClient

from backend.api_routers import frontend_api as frontend


@pytest.fixture
def static_app(tmp_path, monkeypatch):
    root = tmp_path / "public"
    root.mkdir()
    (root / "index.html").write_text('<script type="module" src="app.js"></script>', encoding="utf-8")
    (root / "app.js").write_text("first app", encoding="utf-8")
    (root / "app.css").write_text("body {}", encoding="utf-8")
    (root / "nested").mkdir()
    (root / "nested" / "asset.txt").write_text("nested asset", encoding="utf-8")
    monkeypatch.setattr(frontend, "PUBLIC", root)
    monkeypatch.setattr(frontend, "DEV_MODE", False)

    def create(cache_enabled):
        static_files = frontend.CachedStaticFiles(directory=root, cache_enabled=cache_enabled)
        monkeypatch.setattr(frontend, "static_files", static_files)
        app = FastAPI()

        @app.get("/api/private")
        def private():
            return Response("private", headers={"Cache-Control": "no-store"})

        app.include_router(frontend.router)
        app.mount("/", static_files)
        return TestClient(app), static_files

    return root, create


def test_static_assets_are_cached_and_revalidated(static_app, monkeypatch):
    root, create = static_app
    client, cache = create(True)
    reads = []
    read_bytes = Path.read_bytes

    def count_reads(path):
        reads.append(path)
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", count_reads)
    index = client.get("/")
    assert index.status_code == 200
    assert index.headers["cache-control"] == "public, max-age=0, must-revalidate"
    assert index.headers["content-type"].startswith("text/html")
    assert client.get("/index.html").content == index.content
    assert reads.count(root / "index.html") == 1

    response = client.get("/app.js")
    assert response.content == b"first app"
    assert response.headers["content-type"].startswith(("text/javascript", "application/javascript"))
    etag = response.headers["etag"]
    assert client.get("/app.js").content == b"first app"
    assert reads.count(root / "app.js") == 1
    not_modified = client.get("/app.js", headers={"If-None-Match": etag})
    assert not_modified.status_code == 304 and not not_modified.content
    assert not_modified.headers["etag"] == etag
    assert not_modified.headers["cache-control"] == response.headers["cache-control"]
    assert client.get("/app.js", headers={"If-None-Match": f"W/{etag}"}).status_code == 304
    assert client.get("/app.js", headers={"If-None-Match": "*"}).status_code == 304
    assert client.get("/nested/asset.txt").text == "nested asset"
    assert len(cache._assets) == 3


def test_favicon_ico_redirects_to_svg(static_app):
    root, create = static_app
    favicon = '<svg xmlns="http://www.w3.org/2000/svg"></svg>'
    (root / "favicon.svg").write_text(favicon, encoding="utf-8")
    client, _ = create(True)

    redirect = client.get("/favicon.ico", follow_redirects=False)
    assert redirect.status_code == 307
    assert redirect.headers["location"] == "/favicon.svg"

    response = client.get("/favicon.ico")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/svg+xml"
    assert response.text == favicon


def test_changed_assets_are_not_hidden_by_unchanged_mtime(static_app):
    root, create = static_app
    client, _ = create(True)
    asset = root / "app.js"
    fixed_time_ns = 1_700_000_000_123_456_789
    os.utime(asset, ns=(fixed_time_ns, fixed_time_ns))
    initial = client.get("/app.js")
    asset.write_text("other app", encoding="utf-8")
    os.utime(asset, ns=(fixed_time_ns, fixed_time_ns))

    changed = client.get("/app.js", headers={"If-None-Match": initial.headers["etag"]})
    assert changed.status_code == 200 and changed.content == b"other app"
    assert changed.headers["etag"] != initial.headers["etag"]
    assert client.get("/app.js", headers={
        "If-Modified-Since": initial.headers["last-modified"],
    }).status_code == 200
    assert client.get("/app.js", headers={
        "If-None-Match": initial.headers["etag"],
        "If-Modified-Since": "Wed, 21 Oct 2099 07:28:00 GMT",
    }).status_code == 200


def test_if_modified_since_supports_valid_and_invalid_dates(static_app):
    root, create = static_app
    client, _ = create(True)
    whole_second_ns = 1_700_000_000_000_000_000
    os.utime(root / "app.js", ns=(whole_second_ns, whole_second_ns))
    response = client.get("/app.js")
    assert client.get("/app.js", headers={
        "If-Modified-Since": response.headers["last-modified"],
    }).status_code == 304
    assert client.get("/app.js", headers={"If-Modified-Since": "not a date"}).status_code == 200


def test_head_ranges_and_api_headers_are_preserved(static_app):
    _, create = static_app
    client, _ = create(True)
    response = client.get("/app.js")
    head = client.head("/app.js")
    assert head.status_code == 200 and head.content == b""
    assert head.headers["content-length"] == str(len(response.content))
    assert head.headers["etag"] == response.headers["etag"]
    assert client.head("/", headers={"If-None-Match": client.get("/").headers["etag"]}).status_code == 304
    partial = client.get("/app.js", headers={"Range": "bytes=0-4"})
    assert partial.status_code == 206 and partial.content == b"first"
    assert partial.headers["content-range"] == "bytes 0-4/9"
    assert partial.headers["cache-control"] == response.headers["cache-control"]
    assert client.get("/app.js", headers={
        "Range": "bytes=0-4", "If-None-Match": response.headers["etag"],
    }).status_code == 304
    assert client.get("/app.js", headers={"Range": "bytes=0-4", "If-Range": '"old"'}).status_code == 200
    assert client.get("/app.js", headers={"Range": "bytes=999-1000"}).status_code == 416
    assert client.get("/api/private").headers["cache-control"] == "no-store"
    assert client.get("/missing.txt").status_code == 404
    assert client.get("/..%2foutside.txt").status_code == 404
    assert client.post("/app.js").status_code == 405


def test_cache_disabled_preserves_existing_behavior(static_app, monkeypatch):
    _, create = static_app
    client, cache = create(False)
    assert "cache-control" not in client.get("/app.js").headers
    assert not cache._assets
    monkeypatch.setattr(frontend, "DEV_MODE", True)
    index = client.get("/")
    assert index.headers["cache-control"] == "no-store"
    assert 'src="app.js?v=' in index.text
    head = client.head("/")
    assert head.status_code == 200 and not head.content
    assert int(head.headers["content-length"]) == len(index.content)
    assert not cache._assets


def test_development_index_revalidates_when_javascript_changes(static_app, monkeypatch):
    root, create = static_app
    client, cache = create(True)
    monkeypatch.setattr(frontend, "DEV_MODE", True)
    initial = client.get("/")
    assert 'src="app.js?v=' in initial.text
    assert initial.headers["cache-control"] == "public, max-age=0, must-revalidate"
    assert client.get("/", headers={"If-None-Match": initial.headers["etag"]}).status_code == 304
    script = root / "app.js"
    current = script.stat()
    os.utime(script, ns=(current.st_atime_ns, current.st_mtime_ns + 1_000_000))
    changed = client.get("/", headers={"If-None-Match": initial.headers["etag"]})
    assert changed.status_code == 200
    assert changed.headers["etag"] != initial.headers["etag"]
    assert 'src="app.js?v=' in changed.text
    assert len(cache._assets) == 1


def test_concurrent_requests_share_one_in_memory_read(static_app, monkeypatch):
    root, create = static_app
    client, _ = create(True)
    reads = []
    read_bytes = Path.read_bytes

    def count_reads(path):
        reads.append(path)
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", count_reads)
    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(lambda _: client.get("/app.css"), range(16)))
    assert all(result.status_code == 200 and result.text == "body {}" for result in results)
    assert reads.count(root / "app.css") == 1


def test_changed_during_read_is_retried_before_caching(static_app, monkeypatch):
    root, create = static_app
    client, cache = create(True)
    asset = root / "app.js"
    read_bytes = Path.read_bytes
    reads = []

    def change_during_first_read(path):
        content = read_bytes(path)
        if path == asset:
            reads.append(path)
            if len(reads) == 1:
                path.write_bytes(b"updated content")
        return content

    monkeypatch.setattr(Path, "read_bytes", change_during_first_read)
    response = client.get("/app.js")
    assert response.status_code == 200 and response.content == b"updated content"
    assert len(reads) == 2
    assert cache._assets[asset].content == b"updated content"


def test_repeated_changes_during_read_fail_explicitly(static_app, monkeypatch):
    root, create = static_app
    client, cache = create(True)
    asset = root / "app.js"
    read_bytes = Path.read_bytes
    reads = []

    def always_change(path):
        content = read_bytes(path)
        if path == asset:
            reads.append(path)
            path.write_bytes(content + b"x")
        return content

    monkeypatch.setattr(Path, "read_bytes", always_change)
    with pytest.raises(RuntimeError, match="Static asset changed repeatedly"):
        client.get("/app.js")
    assert len(reads) == 3
    assert asset not in cache._assets


def test_enabled_cache_covers_every_public_file(monkeypatch):
    root = Path(__file__).resolve().parents[1] / "public"
    static_files = frontend.CachedStaticFiles(directory=root, cache_enabled=True)
    monkeypatch.setattr(frontend, "static_files", static_files)
    monkeypatch.setattr(frontend, "PUBLIC", root)
    monkeypatch.setattr(frontend, "DEV_MODE", False)
    app = FastAPI()
    app.include_router(frontend.router)
    app.mount("/", static_files)
    client = TestClient(app)
    files = [path for path in root.rglob("*") if path.is_file()]
    for path in files:
        response = client.get("/" + path.relative_to(root).as_posix())
        assert response.status_code == 200 and response.content == path.read_bytes()
        assert response.headers["cache-control"] == "public, max-age=0, must-revalidate"
        assert client.get(
            "/" + path.relative_to(root).as_posix(),
            headers={"If-None-Match": response.headers["etag"]},
        ).status_code == 304
    assert len(static_files._assets) == len(files)


def test_main_application_uses_enabled_static_cache():
    code = """
from fastapi.testclient import TestClient
from backend.main import app
client = TestClient(app)
for path in ('/', '/index.html', '/app.js', '/app.css', '/analytics.js',
             '/analytics-providers.js', '/analytics-consent.js', '/favicon.svg',
             '/favicon.ico'):
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers['cache-control'] == 'public, max-age=0, must-revalidate'
    assert client.get(path, headers={'If-None-Match': response.headers['etag']}).status_code == 304
assert client.get('/api/config').headers['cache-control'] == 'no-store'
"""
    environment = {**os.environ, "CACHE_STATIC_ASSETS": "true", "EUDAPOLIS_DEV": "true"}
    subprocess.run([sys.executable, "-c", code], env=environment, check=True, capture_output=True, text=True)
