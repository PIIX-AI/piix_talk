"""PIIX Talk web app: the FastAPI application, its guard against other websites, the static UI and the entry point."""

from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config, db, llm
from .api import learning, messages, pings, review, threads
from .api.common import backfill_phrase_contexts
from .api.review import checker

STATIC = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init()
    # An address set in the app wins over LMSTUDIO_URL.
    llm.use_server(db.get_setting("lmstudio_url"))
    backfill_phrase_contexts()
    checker.soon()
    yield
    await llm.close()


app = FastAPI(title="PIIX Talk", lifespan=lifespan)
for area in (threads, pings, messages, learning, review):
    app.include_router(area.router)


LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}

# The page loads nothing from elsewhere, so the policy allows only this app. It also stops another site from showing
# the app in a frame and tricking the learner into clicks. Inline styles stay allowed: the JS writes style="..."
# attributes, and the favicon is a data: URL.
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


@app.middleware("http")
async def local_only(request: Request, call_next):
    # Binding to loopback keeps other machines out, but not other websites open in the learner's browser. A page on
    # another site could post to this API (cross-site request forgery), or reach it under its own domain name pointed
    # at 127.0.0.1 (DNS rebinding) and read the chats. Only requests addressed to a loopback name, and writes sent
    # from this app's own page, are served.
    if urlsplit(f"//{request.headers.get('host', '')}").hostname not in LOCAL_HOSTS:
        return JSONResponse({"detail": "Forbidden host"}, status_code=403)
    if request.method not in ("GET", "HEAD", "OPTIONS") and not same_origin(request):
        return JSONResponse({"detail": "Forbidden origin"}, status_code=403)
    response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    return response


def same_origin(request: Request) -> bool:
    """Whether a write comes from this app's own page. Browsers send Origin on cross-site writes; when it is missing,
    Sec-Fetch-Site still tells a browser's cross-site request apart, while curl and the tests send neither."""
    origin = request.headers.get("origin")
    if origin is not None:
        return urlsplit(origin).netloc == request.headers.get("host")
    return request.headers.get("sec-fetch-site", "same-origin") in ("same-origin", "none")


@app.exception_handler(llm.LLMError)
async def llm_error(_request, exc: llm.LLMError):
    return JSONResponse({"detail": str(exc)}, status_code=502)


class FreshStaticFiles(StaticFiles):
    # "no-cache" makes the browser revalidate (cheap with the ETag), so a restart serves the new UI at once.
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


app.mount("/static", FreshStaticFiles(directory=STATIC), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})


def main() -> None:
    # Loopback only: the app is a personal tool and must not be reachable from the network.
    uvicorn.run(
        "piix_talk.app:app",
        host="127.0.0.1",
        port=config.PORT,
        reload=config.RELOAD,
    )
