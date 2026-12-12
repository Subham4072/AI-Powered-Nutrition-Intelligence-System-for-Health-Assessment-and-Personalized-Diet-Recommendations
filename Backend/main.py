"""
Vitanex AI API - FastAPI Application Entrypoint.

Intelligent Nutrition & Health Backend API providing:
- Supabase Authentication (`/api/auth/*`)
- Authenticated User Profiles & Onboarding (`/api/profile/*`, `/api/health-profile/*`)
- User Dashboard Summary (`/api/dashboard/summary`)
- Daily Food Diary Tracking (`/api/food-diary/*`)
- Symptom Assessment Questionnaires (`/api/symptom-assessment/*`)
- Laboratory Blood Report Intake & Validation (`/api/blood-reports/*`)
- General Educational Nutrition Guide (`/api/recommendations`)
"""

import os
import sys
import logging
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

# Ensure Backend directory is on sys.path whether started from root or Backend/
BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Load environment configuration explicitly from Backend/.env
ENV_PATH = BACKEND_DIR / ".env"
if ENV_PATH.exists():
    load_dotenv(dotenv_path=ENV_PATH)
else:
    load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("vitanex.app")

# Initialize FastAPI application
app = FastAPI(
    title="Vitanex AI API",
    description=(
        "Authenticated Multi-User Backend REST API for Vitanex AI – Intelligent Nutrition & Health platform. "
        "Integrates Supabase Authentication, PostgreSQL Row Level Security, and Supabase Storage."
    ),
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# Configure CORS Middleware for local Vite frontend
cors_origins_env = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
origins = [origin.strip() for origin in cors_origins_env.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# Import API Routers
from routes.health import router as health_router
from routes.auth import router as auth_router
from routes.health_profile import router as health_profile_router, profile_router
from routes.dashboard import router as dashboard_router
from routes.symptom_assessment import (
    router as symptom_assessment_router,
    legacy_router as symptom_assessment_legacy_router,
)
from routes.food_diary import router as food_diary_router
from routes.foods import router as foods_router
from routes.blood_reports import router as blood_reports_router
from routes.recommendations import router as recommendations_router
from routes.deficiency import router as deficiency_router
from routes.meal_plans import router as meal_plans_router
from routes.recipes import router as recipes_router
from routes.progress import router as progress_router

# Register Routers under /api
app.include_router(health_router, prefix="/api")
app.include_router(auth_router, prefix="/api")
app.include_router(profile_router, prefix="/api")
app.include_router(health_profile_router, prefix="/api")
app.include_router(dashboard_router, prefix="/api")
app.include_router(symptom_assessment_router, prefix="/api")
app.include_router(symptom_assessment_legacy_router, prefix="/api")
app.include_router(food_diary_router, prefix="/api")
app.include_router(foods_router, prefix="/api")
app.include_router(blood_reports_router, prefix="/api")
app.include_router(recommendations_router, prefix="/api")
app.include_router(deficiency_router, prefix="/api")
app.include_router(meal_plans_router, prefix="/api")
app.include_router(recipes_router, prefix="/api")
app.include_router(progress_router, prefix="/api")


@app.get("/", summary="Root Index Endpoint")
def read_root():
    """
    Root entry point providing service metadata and navigation links.
    """
    return {
        "app": "Vitanex AI API",
        "description": "Intelligent Nutrition & Health Platform Backend",
        "version": "2.0.0",
        "status": "healthy",
        "documentation": "/docs",
        "health_check": "/api/health",
    }


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", 8000))
    host = os.getenv("HOST", "127.0.0.1")
    uvicorn.run(
        "main:app",
        host=host,
        port=port,
        reload=True,
        app_dir=str(BACKEND_DIR),
        reload_dirs=[str(BACKEND_DIR)],
        reload_excludes=["__pycache__", "*.pyc", ".venv"],
        timeout_keep_alive=65,
    )
