"""Top-level API router."""

from fastapi import APIRouter

from app.api.v1.auth import router as auth_v1_router
from app.api.v1.biometric import router as biometric_v1_router
from app.api.v1.kyc import router as kyc_v1_router
from app.api.v1.payments import router as payments_v1_router
from app.api.v1.staff import router as staff_v1_router
from app.api.v1.staff_insights import router as staff_insights_v1_router
from app.api.v1.transactions import router as transactions_v1_router
from app.api.v1.wallet import router as wallet_v1_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth_v1_router)
api_router.include_router(kyc_v1_router)
api_router.include_router(wallet_v1_router)
api_router.include_router(payments_v1_router)
api_router.include_router(biometric_v1_router)
api_router.include_router(staff_v1_router)
api_router.include_router(staff_insights_v1_router)
api_router.include_router(transactions_v1_router)
