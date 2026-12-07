from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.routing import Match, Mount
from starlette.types import Scope

from app.auth import PinRateLimitError, get_client_ip, is_pin_required, verify_pin_candidate
from app.routers import apps, input as input_router, media, system
from app.schemas import AuthStatusResponse, HealthResponse, PinVerifyRequest
from app.services.linux_ctrl import (
    CommandExecutionError,
    CommandNotFoundError,
    ConfigError,
)

DEFAULT_FRONTEND_DIST_DIR = Path(__file__).resolve().parents[2] / "frontend" / "dist"


class _FrontendMount(Mount):
    """Static SPA mount that never shadows /api or /ws routes (preserving 405 and JSON 404)."""

    def matches(self, scope: Scope) -> tuple[Match, Scope]:
        if scope.get("type") != "http":
            return Match.NONE, {}
        path = scope.get("path", "")
        if path == "/api" or path.startswith("/api/") or path == "/ws" or path.startswith("/ws/"):
            return Match.NONE, {}
        return super().matches(scope)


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

    @application.get("/api/auth/status", response_model=AuthStatusResponse, tags=["auth"])
    def auth_status() -> AuthStatusResponse:
        return AuthStatusResponse(pin_required=is_pin_required())

    @application.post("/api/auth/verify", response_model=HealthResponse, tags=["auth"])
    def verify_pin(payload: PinVerifyRequest, request: Request) -> HealthResponse:
        client_ip = get_client_ip(request.client)
        try:
            valid = verify_pin_candidate(payload.pin, client_ip)
        except PinRateLimitError as exc:
            raise HTTPException(status_code=429, detail="Too many PIN attempts") from exc
        if not valid:
            raise HTTPException(status_code=401, detail="Invalid PIN")
        return HealthResponse()

    application.include_router(apps.router)
    application.include_router(media.router)
    application.include_router(system.router)
    application.include_router(input_router.router)

    # Mount static frontend after API routers while skipping /api/* so 405/JSON 404 stay intact
    dist_dir = frontend_dist_dir if frontend_dist_dir is not None else DEFAULT_FRONTEND_DIST_DIR
    if dist_dir.is_dir():
        application.router.routes.append(
            _FrontendMount("/", app=StaticFiles(directory=dist_dir, html=True), name="frontend")
        )

    return application


app = create_app()

