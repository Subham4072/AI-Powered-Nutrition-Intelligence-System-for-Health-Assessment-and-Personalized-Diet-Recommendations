"""
Supabase PostgreSQL Database Client Service for Vitanex AI Backend.

Provides a unified, reusable Supabase client instance using environment credentials.
Handles robust path resolution for .env, key validation, graceful fallbacks,
and centralized error logging.

SECURITY NOTE:
- The SUPABASE_SERVICE_ROLE_KEY is used exclusively server-side in FastAPI and
  MUST NEVER be exposed to client-side code or public repositories.
- While the application currently operates in demonstration prototype mode without
  individual user authentication, operations use a configurable DEMO_USER_ID.
  This does NOT constitute multi-tenant user isolation. Once authentication
  (e.g., Supabase Auth JWTs) is introduced, user IDs should be derived
  directly from verified authorization tokens.
"""

import os
import logging
from pathlib import Path
from typing import Optional, Dict, Any
from dotenv import load_dotenv

# Ensure backend/.env is reliably found regardless of invocation directory
BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BACKEND_DIR / ".env"
if ENV_PATH.exists():
    load_dotenv(dotenv_path=ENV_PATH)
else:
    load_dotenv()

logger = logging.getLogger("vitanex.supabase")

_supabase_client = None


def get_demo_user_id() -> str:
    """Return the currently configured demonstration user identifier."""
    return os.getenv("DEMO_USER_ID", "subham_demo_001").strip()


def get_supabase_client():
    """
    Returns a singleton Supabase Client instance.
    Uses SUPABASE_SERVICE_ROLE_KEY if provided, or gracefully falls back
    to SUPABASE_ANON_KEY for prototype querying.
    """
    global _supabase_client
    if _supabase_client is not None:
        return _supabase_client

    supabase_url = os.getenv("SUPABASE_URL", "").strip()
    service_role_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    anon_key = os.getenv("SUPABASE_ANON_KEY", "").strip()

    if not supabase_url:
        logger.error(
            "[Supabase] SUPABASE_URL is not set in backend/.env. "
            "Please configure your Supabase Project URL."
        )
        return None

    api_key = service_role_key or anon_key
    if not api_key:
        logger.error(
            "[Supabase] Neither SUPABASE_SERVICE_ROLE_KEY nor SUPABASE_ANON_KEY is configured in backend/.env."
        )
        return None

    if not service_role_key and anon_key:
        logger.info(
            "[Supabase] Running with SUPABASE_ANON_KEY fallback. "
            "To bypass client Row Level Security in server operations, "
            "provide SUPABASE_SERVICE_ROLE_KEY in backend/.env."
        )

    try:
        from supabase import create_client, Client

        _supabase_client = create_client(supabase_url, api_key)
        logger.info(f"[Supabase] Connected to {supabase_url}")
        return _supabase_client
    except Exception as exc:
        logger.error(f"[Supabase] Failed to initialize Supabase client: {exc}")
        return None


def test_supabase_connectivity() -> Dict[str, Any]:
    """
    Test connectivity to the Supabase database.
    Performs a lightweight query against public.blood_reports or public.symptom_assessments.
    """
    client = get_supabase_client()
    if not client:
        return {
            "connected": False,
            "error": "Supabase client could not be initialized. Check SUPABASE_URL and API keys in backend/.env.",
        }

    try:
        # Test query
        res = client.from_("blood_reports").select("id").limit(1).execute()
        return {
            "connected": True,
            "message": "Successfully connected to Supabase PostgreSQL.",
            "data_sample_count": len(res.data) if res.data else 0,
        }
    except Exception as exc:
        err_msg = str(exc)
        if "getaddrinfo failed" in err_msg or "11001" in err_msg:
            return {
                "connected": False,
                "error": (
                    f"DNS resolution failure ([Errno 11001]). Could not resolve Supabase project hostname. "
                    f"Verify that your machine has active internet connectivity and that the project URL "
                    f"'{os.getenv('SUPABASE_URL')}' is active and not paused in Supabase."
                ),
            }
        return {
            "connected": False,
            "error": f"Database query failed: {err_msg}",
        }
