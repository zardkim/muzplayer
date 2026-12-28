import logging
import mimetypes
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import DEFAULT_EXCLUDED_CONTENT_TYPES, GZipMiddleware

from . import activity, artist_links, extract, search_index
from .api import admin, auth, books, collections, extract as extract_api, library, lyrics_admin, marks, me, mixes, news, radio, remote, stations, taste, tokens, videos
from .config import settings
from .db import SessionLocal
from .scanner import mark_interrupted_jobs, start_auto_scan

mimetypes.add_type("application/manifest+json", ".webmanifest")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    with SessionLocal() as db:
        mark_interrupted_jobs(db)
    stop = threading.Event()
    start_auto_scan(stop)
    search_index.rebuild_in_background()  # only when an update changed how the index is built
    artist_links.relink_in_background()  # likewise for songs' artists
    extract.start_worker()  # audio taken out of music videos: jobs left waiting go on
    yield
    stop.set()


app = FastAPI(title="muzplayer", version=settings.version, lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")

# on every response: no framing by other sites, no reading a file as another type than it says
SECURITY_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"SAMEORIGIN"),
    (b"referrer-policy", b"strict-origin-when-cross-origin"),
]


class SecurityHeaders:
    """ASGI middleware (streams pass through as they are, not buffered)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                message["headers"] = [*message.get("headers", []), *SECURITY_HEADERS]
            await send(message)

        await self.app(scope, receive, send_with_headers)


app.add_middleware(activity.AdminChanges)  # the admin's log page
app.add_middleware(SecurityHeaders)
# pages, scripts and JSON go out compressed (a third or less over a phone's network); music,
# video, pictures, downloads and byte ranges as they are
class Compress:
    """GZip, but never for a stream (a song, a transcode, a radio station relayed live: whatever its type)."""

    def __init__(self, app):
        self.app = app
        self.gzip = GZipMiddleware(
            app,
            minimum_size=1024,
            compresslevel=6,
            exclude_content_types=(*DEFAULT_EXCLUDED_CONTENT_TYPES, "application/octet-stream", "application/x-tar", "application/ogg"),
        )

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and not scope["path"].endswith("/stream"):
            await self.gzip(scope, receive, send)
        else:
            await self.app(scope, receive, send)


app.add_middleware(Compress)

API = "/api/v1"
for module in (auth, library, collections, me, taste, marks, mixes, stations, videos, admin, books, radio, news, extract_api, lyrics_admin, remote, tokens):
    app.include_router(module.router, prefix=API)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
def api_not_found(rest: str):
    raise HTTPException(status_code=404, detail="not_found")


# Built Vue app. Unknown paths fall back to index.html for client-side routing.
index_file = settings.static_dir / "index.html"
if index_file.exists():
    class Assets(StaticFiles):
        """The build's files have their content's hash in the name: kept by the browser for good."""

        def file_response(self, *args, **kwargs):
            response = super().file_response(*args, **kwargs)
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            return response

    app.mount("/assets", Assets(directory=settings.static_dir / "assets"), name="assets")

    # The home screen icon picked in Settings (cookie muz_icon, set by the app): written into the page
    # itself. iPhone takes the icon when the page is added to the home screen, from the links the page
    # came with (one changed by a script afterwards may be missed).
    APP_ICONS = ("light", "dark", "pink", "navy")

    def index_html(icon: str | None) -> Response:
        html = index_file.read_text(encoding="utf-8")
        if icon in APP_ICONS and icon != "light":
            html = html.replace('href="/icon-1', f'href="/icon-{icon}-1').replace(
                'href="/manifest.webmanifest"', f'href="/manifest-{icon}.webmanifest"'
            )
        return Response(html, media_type="text/html", headers={"Cache-Control": "no-cache", "Vary": "Cookie"})

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str, request: Request):
        candidate = (settings.static_dir / path).resolve()
        if path and path != "index.html" and candidate.is_file() and candidate.is_relative_to(settings.static_dir.resolve()):
            no_cache = path in ("sw.js",) or path.endswith(".webmanifest")
            return FileResponse(candidate, headers={"Cache-Control": "no-cache"} if no_cache else None)
        return index_html(request.cookies.get("muz_icon"))
