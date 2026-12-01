"""
VaniFlow - Voice-Driven Agentic Workflow Automation
FastAPI main application entry point.
"""
import logging
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from app.core.config import settings
from app.db.database import init_db
from app.api.routes import router
from app.api.websocket import ws_router

logging.basicConfig(
    level=logging.INFO if not settings.DEBUG else logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("VaniFlow starting up...")
    await init_db()
    logger.info("Database initialized and seeded.")
    yield
    logger.info("VaniFlow shutting down.")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Voice-Driven Agentic Workflow Automation for Indian MSME Kirana Shops",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api/v1")
app.include_router(ws_router)


@app.get("/api-info")
async def root():
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "team": "VaaniX",
        "docs": "/docs",
        "health": "/api/v1/health",
    }


# Serve built React frontend in production (Cloud Run single-service deploy)
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
if os.path.isdir(STATIC_DIR):
    assets_dir = os.path.join(STATIC_DIR, "assets")
    if os.path.isdir(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        file_path = os.path.join(STATIC_DIR, full_path)
        if full_path and os.path.isfile(file_path):
            return FileResponse(file_path)
        return FileResponse(os.path.join(STATIC_DIR, "index.html"))
else:
    @app.get("/")
    async def dev_root():
        return {
            "app": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "team": "VaaniX",
            "docs": "/docs",
            "health": "/api/v1/health",
        }
