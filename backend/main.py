"""
FastAPI application entry point.

Configures the application, middleware, and routes.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from backend.config import settings
from backend.models.database import close_db, connect_db
from backend.routes.auth_routes import router as auth_router
from backend.routes.project_routes import router as project_router
from backend.routes.analysis_routes import router as analysis_router

# Configure logging
logging.basicConfig(
    level=logging.DEBUG if settings.app_debug else logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager - connect/disconnect database."""
    logger.info("Starting application...")
    await connect_db()
    yield
    logger.info("Shutting down application...")
    await close_db()


# Create FastAPI application
app = FastAPI(
    title="Proactive Code Defect Detection & CI/CD Risk Prediction System",
    description=(
        "Analyzes Python repositories, identifies code-quality issues, "
        "predicts software defect risk and CI/CD build-failure risk, "
        "explains model predictions, and provides actionable recommendations."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.effective_allowed_origins,
    allow_origin_regex=settings.cors_origin_regex or None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=1000)

# Register routers — all under /api prefix
app.include_router(auth_router,     prefix="/api")
app.include_router(project_router,  prefix="/api")
app.include_router(analysis_router, prefix="/api")


@app.get("/")
async def root():
    """Root endpoint - application info."""
    return {
        "name": "Proactive Code Defect Detection & CI/CD Risk Prediction System",
        "version": "1.0.0",
        "status": "running",
        "docs": "/docs",
    }


@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "version": "1.0.0"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "backend.main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=settings.app_debug,
    )
