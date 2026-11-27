"""FastAPI application entry point."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from backend.app.ai.verification_adapter import RealAIVerificationAdapter
from backend.app.api.router import api_router
from backend.app.core.config import Settings, settings as default_settings
from backend.app.core.errors import BackendError
from backend.app.security.users import DevUserDirectory
from backend.app.services.payment_policy import DefaultPaymentAuthorizationPolicy


def create_app(cfg: Settings | None = None) -> FastAPI:
    active_settings = cfg or default_settings
    app = FastAPI(title=active_settings.app_name, version="0.1.0")
    app.state.settings = active_settings
    app.state.user_directory = DevUserDirectory()
    app.state.verification_adapter = RealAIVerificationAdapter(
        fixtures_enabled=active_settings.biometric_fixtures_enabled
    )
    app.state.payment_policy = DefaultPaymentAuthorizationPolicy()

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
