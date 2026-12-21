
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.routes.chat import router as chat_router
from backend.routes.dashboard import router as dashboard_router
from backend.routes.voice import router as voice_router

from backend.config import settings
from backend.database.init_db import init_db
from backend.routes.auth import router as auth_router
from backend.routes.profile import router as profile_router
from backend.routes.detection import router as detection_router

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.API_VERSION,
    description="AI-powered crop disease investigator and smart farming assistant."
)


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


app.include_router(auth_router)
app.include_router(profile_router)
app.include_router(detection_router)
app.include_router(chat_router)
app.include_router(dashboard_router)
app.include_router(voice_router)

@app.get("/")
def home():
    return {
        "message": "Welcome to CropSage Backend!",
        "status": "running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "project": "CropSage"
    }
