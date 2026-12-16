"""ReMedina backend. Run: uvicorn app.main:app --app-dir backend --port 8000"""
from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from sqlalchemy import select

from .config import REPO_DIR, get_settings
from .services.clock import demo_clock_str
from .db import SessionLocal, init_db
from .logging_setup import setup_logging
from .models import Neighbourhood
from .routers import admin, collab, game, missions, qr, rafiq_support, rafiq_tools, vision, worker
from .ws import manager

API = "/api/v1"
FIXTURES_PATH = Path(__file__).resolve().parent / "mock" / "fixtures.json"
log = logging.getLogger("reloop")


def load_fixtures() -> dict:
    try:
        return json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    setup_logging(s.log_level)
    init_db()
    if s.auto_seed:
        with SessionLocal() as db:
            if db.scalar(select(Neighbourhood).limit(1)) is None:
                from .seed.seed import seed_all
                seed_all(db)
                log.info("empty database seeded with DEMO data")
    log.info(f"backend ready (mock_mode={s.mock_mode}, n8n={'on' if s.n8n_base_url else 'off'}, "
             f"heat_live={s.heat_live})")
    print_lan_urls()
    yield


def print_lan_urls() -> None:
    """Startup banner: the URLs a phone on the same Wi-Fi must use (uvicorn must run with --host 0.0.0.0)."""
    from .services.netinfo import server_info

    info = server_info()
    lines = ["", "=" * 64, f"ReMedina backend - laptop LAN IPs: {', '.join(info['lan_ips']) or 'none (offline?)'}"]
    for ip in info["lan_ips"] or ["localhost"]:
        lines += [f"  dashboard : http://{ip}:{info['port']}/dashboard/",
                  f"  game API  : http://{ip}:{info['port']}/api/v1   (game settings: server URL http://{ip}:{info['port']})"]
    lines += ["  (phone and laptop on the same network; uvicorn --host 0.0.0.0; firewall TCP %d allowed)" % info["port"],
              "=" * 64, ""]
    print("\n".join(lines), flush=True)


app = FastAPI(
    title="ReMedina API",
    version="0.1.0",
    description="Backend for ReMedina (game, workers, missions, heat, Rafiq tools, collaborators). "
                "Human guide: docs/API_CONTRACT.md. Set MOCK_MODE=1 to get fixtures for every endpoint.",
    lifespan=lifespan,
)
# CORS: every origin (game on a phone, dashboard from a LAN IP, Unreal web views). DEMO only, no cookies (decision #69).
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
                   expose_headers=["X-ReMedina-Mock"])

for r in (game.router, qr.router, worker.router, missions.router, collab.router, admin.router, vision.router,
          rafiq_tools.router, rafiq_support.router):
    app.include_router(r, prefix=API)

from .routers import delivery as delivery_router  # noqa: E402  Part D: delivery verification + daily payment

app.include_router(delivery_router.router, prefix=API)
from .routers import collab_platform  # noqa: E402  collaborator platform (decision #67)

app.include_router(collab_platform.router, prefix=API)
from .routers import game_progress  # noqa: E402  game: progress, rewards, new week (decision #70)

app.include_router(game_progress.router, prefix=API)


@app.websocket("/ws/neighbourhood/{nb_id}")
async def ws_alias(websocket: WebSocket, nb_id: str):  # same socket without the /api/v1 prefix
    await game._ws_loop(websocket, nb_id)


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/docs")


@app.get("/health", tags=["meta"])
def health():
    s = get_settings()
    return {"ok": True, "mock_mode": s.mock_mode, "db": s.db_url.split(":", 1)[0],
            "n8n": bool(s.n8n_base_url), "heat_live": s.heat_live, "demo_clock": demo_clock_str()}


@app.get("/api/v1/server-info", tags=["meta"], summary="LAN IPs and URLs for the game settings screen (public)")
def server_info_endpoint(request: Request):
    from .services.netinfo import server_info

    return server_info(request.url.port)


DASHBOARD_DIR = (REPO_DIR / "dashboard").resolve()  # absolute: works whatever the current directory is


def _dashboard_file(name: str):
    from fastapi.responses import FileResponse

    p = (DASHBOARD_DIR / (name or "index.html")).resolve()
    if p.parent != DASHBOARD_DIR or not p.is_file():
        return JSONResponse({"error": "not_found"}, 404)
    return FileResponse(p, headers={"Cache-Control": "no-cache"})


@app.get("/dashboard", include_in_schema=False)
def dashboard_root_redirect():
    return RedirectResponse("/dashboard/")  # relative URLs (app.js, app.css) need the trailing slash


@app.get("/dashboard/", include_in_schema=False)
def dashboard_index():
    return _dashboard_file("index.html")


@app.get("/dashboard/{name}", include_in_schema=False)
def dashboard_file(name: str):
    return _dashboard_file(name)


@app.get("/collector", include_in_schema=False)
def collector_page():
    return RedirectResponse("/dashboard/collector.html")


# ---------------- MOCK_MODE ----------------
def match_fixture(method: str, path: str, fixtures: dict) -> str | None:
    """Match "METHOD /path/{param}" fixture keys against a concrete path (literal segments win)."""
    best = None
    for key in fixtures:
        m, _, tpl = key.partition(" ")
        if m != method:
            continue
        a, b = tpl.strip("/").split("/"), path.strip("/").split("/")
        if len(a) != len(b):
            continue
        if all(x == y or (x.startswith("{") and x.endswith("}")) for x, y in zip(a, b)):
            params = sum(1 for x in a if x.startswith("{"))
            if best is None or params < best[0]:
                best = (params, key)
    return best[1] if best else None



@app.middleware("http")
async def mock_mode(request: Request, call_next):
    if not get_settings().mock_mode or not request.url.path.startswith(API):
        return await call_next(request)
    fixtures = load_fixtures()
    key = match_fixture(request.method, request.url.path[len(API):], fixtures)
    if key is not None:
        fx = fixtures[key]
        for ev in fx.get("events", []):
            await manager.broadcast(ev.get("_room"), {k: v for k, v in ev.items() if k != "_room"})
        if "text" in fx:
            return PlainTextResponse(fx["text"], media_type=fx.get("media_type", "text/plain"))
        return JSONResponse(fx["response"], status_code=fx.get("status", 200), headers={"X-ReMedina-Mock": "1"})
    return await call_next(request)


# ---------------- OpenAPI: attach fixture examples to every documented response ----------------
def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(title=app.title, version=app.version, description=app.description, routes=app.routes)
    fixtures = load_fixtures()
    for path, ops in schema.get("paths", {}).items():
        for method, op in ops.items():
            fx = fixtures.get(f"{method.upper()} {path[len(API):]}")
            if not fx:
                continue
            content = op.setdefault("responses", {}).setdefault("200", {"description": "OK"}).setdefault("content", {})
            if "response" in fx:
                content.setdefault("application/json", {})["example"] = fx["response"]
            elif "text" in fx:
                content["text/csv"] = {"example": fx["text"]}
    app.openapi_schema = schema
    return schema


app.openapi = custom_openapi
