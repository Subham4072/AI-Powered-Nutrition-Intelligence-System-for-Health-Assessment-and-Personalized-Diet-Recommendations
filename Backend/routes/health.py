"""
Health Check Route.
"""

from fastapi import APIRouter
from services.supabase_service import test_supabase_connectivity
from utils.helpers import standard_response

router = APIRouter(tags=["Health"])


@router.get("/health", summary="Backend Health Check")
def get_health():
    """
    Returns API health status for frontend connectivity validation.
    """
    return {
        "status": "success",
        "message": "Vitanex AI Backend is running",
    }


@router.get("/health/db", summary="Supabase Database Connectivity Check")
def get_db_health():
    """
    Checks real-time connectivity between FastAPI backend and Supabase PostgreSQL.
    """
    result = test_supabase_connectivity()
    return standard_response(
        status="success" if result.get("connected") else "warning",
        message=result.get("message") or result.get("error", "Database check completed"),
        data=result,
    )
