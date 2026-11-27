"""FastAPI application entry point."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.ai.verification_adapter import RealAIVerificationAdapter
from app.api.router import api_router
from app.core.config import Settings, settings as default_settings
from app.core.errors import BackendError
from app.security.users import DevUserDirectory
from app.services.payment_policy import DefaultPaymentAuthorizationPolicy


def create_app(cfg: Settings | None = None) -> FastAPI:
    active_settings = cfg or default_settings
    app = FastAPI(title=active_settings.app_name, version="0.1.0")
    app.state.settings = active_settings
    app.state.user_directory = DevUserDirectory()
    app.state.verification_adapter = RealAIVerificationAdapter(
        fixtures_enabled=active_settings.biometric_fixtures_enabled,
        cfg=active_settings,
    )
    app.state.payment_policy = DefaultPaymentAuthorizationPolicy()

    cors_origins = active_settings.cors_allow_origins or (
        ["*"] if active_settings.app_env.lower() == "development" else []
    )
    if cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cors_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "PUT", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type"],
        )

    @app.exception_handler(BackendError)
    async def backend_error_handler(_: Request, exc: BackendError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    @app.get("/health", tags=["health"])
    def health_check() -> dict[str, str]:
        return {"status": "ok", "service": "bea-kyc-backend"}

    app.include_router(api_router)
    return app


app = create_app()
