"""FastAPI application entrypoint for Landscape Spec Auto-Generator."""
from __future__ import annotations

from contextlib import asynccontextmanager
import os
import threading
import time
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from app.builders.base_template_gen import ensure_base_templates
from app.config import ROOT_DIR, ensure_directories
from app.database import init_db
from app.routers import ai_chat, chapters, cover, export, sample, settings, special_specs, style_template, workspace, toc


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_directories()
    init_db()
    ensure_base_templates(force=False)
    yield


app = FastAPI(
    title="조경공사 시방서 자동 작성 프로그램 (Landscape Spec Auto-Generator)",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(workspace.router)
app.include_router(toc.router)
app.include_router(chapters.router)
app.include_router(special_specs.router)
app.include_router(cover.router)
app.include_router(export.router)
app.include_router(sample.router)
app.include_router(style_template.router)
app.include_router(settings.router)
app.include_router(ai_chat.router)


def _compute_backend_mtime() -> int:
    app_dir = ROOT_DIR / "backend" / "app"
    dist_index = ROOT_DIR / "frontend" / "dist" / "index.html"
    try:
        mtimes = [p.stat().st_mtime for p in app_dir.rglob("*.py")]
        if dist_index.exists():
            mtimes.append(dist_index.stat().st_mtime)
        return int(max(mtimes, default=0))
    except Exception:
        return 0


_BOOT_CODE_MTIME = _compute_backend_mtime()


@app.get("/api/health")
def health() -> dict[str, str | int]:
    return {
        "status": "ok",
        "app": "Landscape Spec Auto-Generator",
        "code_mtime": _BOOT_CODE_MTIME,
    }


@app.post("/api/system/shutdown")
def system_shutdown() -> dict[str, str]:
    """Gracefully stop the local background server (for windowless pythonw.exe mode)."""
    def _exit_soon() -> None:
        time.sleep(0.4)
        os._exit(0)

    threading.Thread(target=_exit_soon, daemon=True).start()
    return {"status": "shutting_down"}


# Serve built React SPA with client-side route fallback if dist exists
_FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"
if _FRONTEND_DIST.exists():
    _ASSETS = _FRONTEND_DIST / "assets"
    if _ASSETS.exists():
        app.mount("/assets", StaticFiles(directory=str(_ASSETS)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        candidate = _FRONTEND_DIST / full_path
        if full_path and candidate.exists() and candidate.is_file():
            return FileResponse(str(candidate))
        if full_path == "favicon.ico":
            return Response(status_code=204)
        return FileResponse(
            str(_FRONTEND_DIST / "index.html"),
            headers={
                "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
                "Pragma": "no-cache",
                "Expires": "0",
            },
        )
