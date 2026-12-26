from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.config import settings
from backend.database.init_db import init_db
from backend.routes.auth import router as auth_router
from backend.routes.chat import history_router, router as chat_router
from backend.routes.dashboard import router as dashboard_router
from backend.routes.detection import router as detection_router, upload_router
from backend.routes.profile import router as profile_router
from backend.routes.tools import router as tools_router
from backend.routes.voice import router as voice_router

FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.API_VERSION,
    description="AI-powered crop disease investigator and smart farming assistant.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5500",
        "http://127.0.0.1:5500",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup_event():
    init_db()


# API routers
app.include_router(auth_router)
app.include_router(profile_router)
app.include_router(detection_router)
app.include_router(upload_router)
app.include_router(chat_router)
app.include_router(history_router)
app.include_router(dashboard_router)
app.include_router(tools_router)
app.include_router(voice_router)

# Static assets
if (FRONTEND_DIR / "static").is_dir():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR / "static")), name="static")


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "project": "CropSage",
    }


@app.get("/config")
def public_config():
    return {
        "ok": True,
        "google_client_id": settings.GOOGLE_CLIENT_ID,
    }


# Serve frontend HTML pages directly (same-origin so HTTP-only cookies work seamlessly)
@app.get("/")
@app.get("/index.html")
def serve_index():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/login.html")
def serve_login():
    return FileResponse(FRONTEND_DIR / "login.html")


@app.get("/signup.html")
def serve_signup():
    return FileResponse(FRONTEND_DIR / "signup.html")


@app.get("/dashboard.html")
def serve_dashboard():
    return FileResponse(FRONTEND_DIR / "dashboard.html")


@app.get("/tools.html")
def serve_tools():
    return FileResponse(FRONTEND_DIR / "tools.html")
