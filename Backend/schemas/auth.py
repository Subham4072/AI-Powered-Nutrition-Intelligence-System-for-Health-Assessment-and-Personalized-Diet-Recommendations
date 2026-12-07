"""
Pydantic Schemas for Authentication Endpoints.
"""

from typing import Optional
from pydantic import BaseModel, Field


class SignupRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100, description="User's full name")
    email: str = Field(..., min_length=5, max_length=254, description="Email address")
    password: str = Field(..., min_length=6, max_length=128, description="Account password")


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=254, description="Email address")
    password: str = Field(..., min_length=1, max_length=128, description="Account password")
    remember_me: Optional[bool] = Field(True, description="Persist session cookie across restarts")


class RefreshRequest(BaseModel):
    refresh_token: Optional[str] = Field(None, description="Optional refresh token if not using cookies")


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=254, description="Registered email address")

