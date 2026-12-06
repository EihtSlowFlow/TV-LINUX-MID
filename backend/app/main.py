from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.routers import apps, media, system
from app.schemas import HealthResponse
from app.services.linux_ctrl import (
    CommandExecutionError,
    CommandNotFoundError,
    ConfigError,
)

DEFAULT_FRONTEND_DIST_DIR = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def create_app(frontend_dist_dir: Path | None = None) -> FastAPI:
    """Build the FastAPI application and conditionally mount the compiled PWA frontend."""
    application = FastAPI(title="Linux TV Remote API", version="0.1.0")

    @application.exception_handler(ConfigError)
    async def handle_config_error(_request: Request, _exc: ConfigError) -> JSONResponse:
        return JSONResponse(status_code=500, content={"detail": "Server configuration error"})

    @application.exception_handler(CommandNotFoundError)
    async def handle_command_not_found(_request: Request, _exc: CommandNotFoundError) -> JSONResponse:
        return JSONResponse(status_code=500, content={"detail": "System command unavailable"})

    @application.exception_handler(CommandExecutionError)
    async def handle_command_failed(_request: Request, _exc: CommandExecutionError) -> JSONResponse:
        return JSONResponse(status_code=500, content={"detail": "System command failed"})

    @application.get("/api/health", response_model=HealthResponse, tags=["health"])
    def health() -> HealthResponse:
        return HealthResponse()

    application.include_router(apps.router)
    application.include_router(media.router)
    application.include_router(system.router)

    # Mount static frontend after API routers so /api/* endpoints are never shadowed
    dist_dir = frontend_dist_dir if frontend_dist_dir is not None else DEFAULT_FRONTEND_DIST_DIR
    if dist_dir.is_dir():
        application.mount("/", StaticFiles(directory=dist_dir, html=True), name="frontend")

    return application


app = create_app()

