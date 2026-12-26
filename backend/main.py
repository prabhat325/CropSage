from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.config import settings
from backend.database.init_db import init_db
from backend.routes.auth import router as auth_router
from backend.routes.profile import router as profile_router
from backend.routes.detection import router as detection_router
from backend.routes.chat import router as chat_router
from backend.routes.dashboard import router as dashboard_router
from backend.routes.voice import router as voice_router

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.API_VERSION,
    description="AI-powered crop disease investigator and smart farming assistant."
)

# Locate frontend folder from the project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = PROJECT_ROOT / "frontend"

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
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

# Backend API routes
app.include_router(auth_router)
app.include_router(profile_router)
app.include_router(detection_router)
app.include_router(chat_router)
app.include_router(dashboard_router)
app.include_router(voice_router)

# Serve CSS, JavaScript, SVG and other frontend assets
app.mount(
    "/static",
    StaticFiles(directory=FRONTEND_DIR / "static"),
    name="static"
)

# Frontend homepage
@app.get("/", include_in_schema=False)
def home():
    return FileResponse(FRONTEND_DIR / "index.html")

@app.get("/index.html", include_in_schema=False)
def index_page():
    return FileResponse(FRONTEND_DIR / "index.html")

@app.get("/login.html", include_in_schema=False)
def login_page():
    return FileResponse(FRONTEND_DIR / "login.html")

@app.get("/dashboard.html", include_in_schema=False)
def dashboard_page():
    return FileResponse(FRONTEND_DIR / "dashboard.html")

# Backend health check
@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "project": "CropSage"
    }