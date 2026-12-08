"""
Supabase PostgreSQL & Authentication Client Service for Vitanex AI Backend.

Provides:
- `get_supabase_client()` for stateless Supabase Auth operations (`sign_up`, `sign_in`, `get_user`).
- `get_authed_supabase_client(access_token)` creating an isolated, per-request Supabase
  client carrying the authenticated user's verified JWT so PostgreSQL Row Level Security
  (auth.uid()) is strictly enforced on every query and storage operation.

Uses HTTP/1.1 without idle keep-alive sockets (`max_keepalive_connections=0`) so idle
Cloudflare/Supabase connections are never dropped with `Server disconnected` errors
after 1-2 minutes of inactivity.
"""

import os
import logging
from pathlib import Path
from typing import Dict, Any
import httpx
from dotenv import load_dotenv
from supabase import create_client, Client, ClientOptions

# Ensure Backend/.env is reliably loaded regardless of working directory
BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BACKEND_DIR / ".env"
if ENV_PATH.exists():
    load_dotenv(dotenv_path=ENV_PATH)
else:
    load_dotenv()

logger = logging.getLogger("vitanex.supabase")

_auth_client: Client | None = None


def _build_http_client() -> httpx.Client:
    """Create an httpx client configured to avoid stale idle HTTP/2 keep-alive disconnects."""
    return httpx.Client(
        http2=False,
        timeout=httpx.Timeout(25.0, connect=10.0),
        limits=httpx.Limits(max_keepalive_connections=0, max_connections=50),
    )


def _get_credentials() -> tuple[str, str]:
    supabase_url = os.getenv("SUPABASE_URL", "").strip()
    supabase_key = (
        os.getenv("SUPABASE_KEY", "").strip()
        or os.getenv("SUPABASE_ANON_KEY", "").strip()
        or os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    )
    return supabase_url, supabase_key


def reset_supabase_client() -> None:
    """Reset cached auth client after transient transport failures."""
    global _auth_client
    _auth_client = None


def get_supabase_client() -> Client | None:
    """
    Returns a Supabase client configured with the project URL and API key
    for authentication & health checks. Never stores user session state globally.
    """
    global _auth_client
    if _auth_client is not None:
        return _auth_client

    supabase_url, api_key = _get_credentials()

    if not supabase_url or not api_key:
        logger.error(
            "[Supabase] Missing SUPABASE_URL or SUPABASE_KEY in Backend/.env."
        )
        return None

    try:
        opts = ClientOptions(
            auto_refresh_token=False,
            persist_session=False,
            httpx_client=_build_http_client(),
        )
        _auth_client = create_client(supabase_url, api_key, options=opts)
        logger.info(f"[Supabase] Initialized cloud client for {supabase_url}")
        return _auth_client
    except Exception as exc:
        logger.error(f"[Supabase] Client initialization failed: {exc}")
        return None


def get_authed_supabase_client(access_token: str) -> Client:
    """
    Create a per-request Supabase client authenticated with the verified user's JWT.
    This guarantees:
    1. Zero shared mutable session state across concurrent user requests.
    2. PostgreSQL Row Level Security (`auth.uid()`) is actively enforced by Supabase.
    """
    supabase_url, api_key = _get_credentials()

    if not supabase_url or not api_key:
        raise RuntimeError("SUPABASE_URL or SUPABASE_KEY is not configured in Backend/.env.")

    opts = ClientOptions(
        headers={"Authorization": f"Bearer {access_token}"},
        auto_refresh_token=False,
        persist_session=False,
        httpx_client=_build_http_client(),
    )
    return create_client(supabase_url, api_key, options=opts)


def test_supabase_connectivity() -> Dict[str, Any]:
    """
    Lightweight connectivity check against Supabase REST endpoint.
    """
    client = get_supabase_client()
    if not client:
        return {
            "connected": False,
            "error": "Supabase client could not be initialized. Check SUPABASE_URL and SUPABASE_KEY in Backend/.env.",
        }

    try:
        res = client.from_("blood_reports").select("id").limit(1).execute()
        return {
            "connected": True,
            "message": "Successfully connected to Supabase Cloud PostgreSQL.",
            "data_sample_count": len(res.data) if res.data else 0,
        }
    except Exception as exc:
        err_msg = str(exc)
        if "getaddrinfo failed" in err_msg or "11001" in err_msg:
            return {
                "connected": False,
                "error": (
                    "DNS resolution failure ([Errno 11001]). Could not resolve Supabase project hostname."
                ),
            }
        return {
            "connected": False,
            "error": f"Database connectivity check failed: {err_msg}",
        }
