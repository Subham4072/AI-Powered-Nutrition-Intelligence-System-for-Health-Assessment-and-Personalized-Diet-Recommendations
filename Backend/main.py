"""
Vitanex AI API - FastAPI Application Entrypoint.

Intelligent Nutrition & Health Backend API providing:
- Health profile management
- Symptom assessment questionnaires
- Daily food diary tracking
- Laboratory blood report intake & validation
- Dietary recommendations & meal planning
"""

import os
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

# Load environment configuration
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
        "Backend REST API for Vitanex AI – Intelligent Nutrition & Health platform. "
        "Integrates Supabase PostgreSQL database storage, dietary intelligence, "
        "and extensible endpoints for future machine learning modules."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# Configure CORS Middleware
# Only permit local Vite frontend origins during development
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
from routes.health_profile import router as health_profile_router
from routes.symptom_assessment import router as symptom_assessment_router
from routes.food_diary import router as food_diary_router
from routes.blood_reports import router as blood_reports_router
from routes.recommendations import router as recommendations_router

# Register Routers under /api
app.include_router(health_router, prefix="/api")
app.include_router(health_profile_router, prefix="/api")
app.include_router(symptom_assessment_router, prefix="/api")
app.include_router(food_diary_router, prefix="/api")
app.include_router(blood_reports_router, prefix="/api")
app.include_router(recommendations_router, prefix="/api")


@app.get("/", summary="Root Index Endpoint")
def read_root():
    """
    Root entry point providing service metadata and navigation links.
    """
    return {
        "app": "Vitanex AI API",
        "description": "Intelligent Nutrition & Health Platform Backend",
        "version": "1.0.0",
        "status": "healthy",
        "documentation": "/docs",
        "health_check": "/api/health",
    }


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", 8000))
    host = os.getenv("HOST", "127.0.0.1")
    uvicorn.run("main:app", host=host, port=port, reload=True)

