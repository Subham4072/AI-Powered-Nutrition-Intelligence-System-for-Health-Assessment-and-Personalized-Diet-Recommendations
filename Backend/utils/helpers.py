"""
Helper utilities for standardized API responses and configurations.
"""

from typing import Any, Dict, Optional


def standard_response(
    status: str = "success",
    message: str = "",
    data: Optional[Any] = None,
    meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Produce a consistent API response dictionary.
    """
    response: Dict[str, Any] = {
        "status": status,
        "message": message,
    }
    if data is not None:
        response["data"] = data
    if meta is not None:
        response["meta"] = meta
    return response

