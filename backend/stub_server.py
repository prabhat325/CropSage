"""stub_server.py - TEMPORARY test backend so Twinkle can run the whole frontend flow
before Trisha's real FastAPI app is ready. Uses the real SQLite layer (db.py) but
returns FAKE diagnoses. Do NOT ship this; replace with the real backend.

Run (from this backend folder, venv active; stop any python -m http.server first):
    python -m uvicorn stub_server:app --port 8000 --reload
Then open http://localhost:8000/auth/dev-login  (signs you in as a test farmer)
"""
import os
import random
import secrets
import uuid
from datetime import date, timedelta
from typing import Optional

from fastapi import Cookie, FastAPI, File, Form, UploadFile
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import db

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")   # set to enable real Google verification
DEV_LOGIN = os.getenv("DEV_LOGIN", "1") == "1"          # test login without Google
MAX_BYTES = 5 * 1024 * 1024
UPLOAD_DIR = os.path.join("data", "uploads")
FRONTEND_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "frontend")

app = FastAPI(title="CropSage stub backend")
SESSIONS: dict[str, int] = {}                            # token -> user_id (in memory)


@app.on_event("startup")
def _startup():
    db.init_db()
    os.makedirs(UPLOAD_DIR, exist_ok=True)


# ----------------------------------------------------------------- helpers
def ok(data=None):
    return JSONResponse({"ok": True, "data": data, "error": None})


def fail(message, status=400):
    return JSONResponse({"ok": False, "data": None, "error": message}, status_code=status)


def current_user_id(token: Optional[str]) -> Optional[int]:
    return SESSIONS.get(token) if token else None


def start_session(user, redirect: Optional[str] = None):
    token = secrets.token_urlsafe(32)
    SESSIONS[token] = user.id
    resp = RedirectResponse(redirect, status_code=303) if redirect else ok({"name": user.name})
    resp.set_cookie("session", token, httponly=True, samesite="lax", max_age=7 * 24 * 3600)
    return resp


# -------------------------------------------------------------------- auth
class GoogleLogin(BaseModel):
    credential: str


@app.post("/auth/google")
def auth_google(body: GoogleLogin):
    if not GOOGLE_CLIENT_ID:
        return fail("Stub: set GOOGLE_CLIENT_ID to verify Google tokens, or use /auth/dev-login", 501)
    from google.auth.transport import requests as g_requests
    from google.oauth2 import id_token
    try:
        info = id_token.verify_oauth2_token(body.credential, g_requests.Request(), GOOGLE_CLIENT_ID)
    except Exception as e:
        return fail(f"Invalid Google token: {e}", 401)
    user = db.get_or_create_user(info["sub"], info.get("email", ""), info.get("name", "Farmer"), info.get("picture"))
    return start_session(user)


@app.get("/auth/dev-login")
def dev_login():
    if not DEV_LOGIN:
        return fail("Dev login disabled", 404)
    user = db.get_or_create_user("dev-user-1", "dev@example.com", "Test Farmer")
    return start_session(user, redirect="/index.html")


@app.post("/auth/logout")
def logout(session: Optional[str] = Cookie(None)):
    SESSIONS.pop(session, None)
    resp = ok()
    resp.delete_cookie("session")
    return resp


# ----------------------------------------------------------- fake "AI" logic
FAKE_DETECTIONS = [("tomato", "Early blight"), ("tomato", "Late blight"),
                   ("potato", "Late blight"), ("potato", "Healthy")]
SOURCES = [{"title": "Sample advisory (stub data)", "url": "https://www.icar.org.in/"}]


def fake_chat_reply(message: str, language: str) -> str:
    m = message.lower()
    if any(w in m for w in ("weather", "rain", "spray", "mausam", "मौसम", "छिड़काव")):
        return ("(stub) Good spraying window tomorrow morning: low wind, no rain expected."
                if language == "en" else "(स्टब) कल सुबह छिड़काव के लिए ठीक रहेगा: हवा कम, बारिश नहीं।")
    if any(w in m for w in ("price", "mandi", "wheat", "भाव", "मंडी")):
        return ("(stub) Wheat: Mandi A Rs 2,300/qtl, Mandi B Rs 2,350/qtl (sample prices)."
                if language == "en" else "(स्टब) गेहूँ: मंडी A ₹2,300/क्विंटल, मंडी B ₹2,350/क्विंटल (नमूना भाव)।")
    return ("(stub) I got your question. The real assistant will answer here once the agents are connected."
            if language == "en" else "(स्टब) आपका सवाल मिल गया। एजेंट जुड़ने पर असली जवाब यहाँ मिलेगा।")


# -------------------------------------------------------------------- chat
class ChatIn(BaseModel):
    message: str
    language: str = "en"


@app.post("/chat")
def chat(body: ChatIn, session: Optional[str] = Cookie(None)):
    uid = current_user_id(session)
    if uid is None:
        return fail("Not signed in", 401)
    text = body.message.strip()
    if not text:
        return fail("Please type a question.")
    lang = body.language if body.language in ("en", "hi") else "en"
    reply = fake_chat_reply(text, lang)
    db.add_recommendation(uid, text, reply, lang, SOURCES)
    return ok({"reply": reply, "sources": SOURCES})


@app.post("/upload")
async def upload(file: UploadFile = File(...), message: str = Form(""), language: str = Form("en"),
                 session: Optional[str] = Cookie(None)):
    uid = current_user_id(session)
    if uid is None:
        return fail("Not signed in", 401)
    if file.content_type not in ("image/jpeg", "image/png"):
        return fail("Only JPG or PNG photos are allowed.")
    content = await file.read()
    if len(content) > MAX_BYTES:
        return fail("Photo is larger than 5 MB.")
    lang = language if language in ("en", "hi") else "en"

    ext = ".png" if file.content_type == "image/png" else ".jpg"
    path = os.path.join(UPLOAD_DIR, f"{uuid.uuid4().hex}{ext}")
    with open(path, "wb") as f:
        f.write(content)

    crop, disease = random.choice(FAKE_DETECTIONS)
    confidence = round(random.uniform(0.45, 0.97), 2)
    det = db.add_detection(uid, path, crop, disease, confidence)
    reply = (f"(stub) This looks like {disease} on {crop}. Treatment advice will appear here from official sources."
             if lang == "en" else f"(स्टब) यह {crop} में {disease} जैसा लगता है। उपचार की सलाह यहाँ स्रोत के साथ दिखेगी।")
    db.add_recommendation(uid, message or "[leaf photo]", reply, lang, SOURCES, detection_id=det.id)
    return ok({"reply": reply, "sources": SOURCES,
               "detection": {"crop": crop, "disease": disease, "confidence": confidence,
                             "low_confidence": det.low_confidence}})


@app.get("/history")
def history(session: Optional[str] = Cookie(None)):
    uid = current_user_id(session)
    if uid is None:
        return fail("Not signed in", 401)
    return ok(db.get_history(uid))


# -------------------------------------------------------------- dashboard
@app.get("/dashboard")
def dashboard(language: str = "en", session: Optional[str] = Cookie(None)):
    uid = current_user_id(session)
    if uid is None:
        return fail("Not signed in", 401)
    user = db.get_user(uid)
    today = date.today()
    rain = [10, 20, 60, 70, 15]
    wind = [8, 10, 18, 22, 9]
    forecast = [{"date": (today + timedelta(days=i)).isoformat(), "temp_max": 27 + i % 3,
                 "temp_min": 14 + i % 2, "rain_chance": rain[i], "wind_kmh": wind[i]} for i in range(5)]
    best = next(f for f in forecast if f["rain_chance"] < 30 and f["wind_kmh"] < 15)
    hi = language == "hi"
    weather = {
        "location": "Lucknow, Uttar Pradesh", "as_of": today.isoformat(), "cached": False,
        "forecast": forecast,
        "spray_advice": (f"(स्टब) छिड़काव के लिए सबसे अच्छा दिन: {best['date']} (हवा कम, बारिश की संभावना कम)।" if hi
                         else f"(stub) Best day to spray: {best['date']} (low wind, low chance of rain)."),
        "irrigation_advice": ("(स्टब) 3-4 दिन में बारिश की संभावना है, सिंचाई रोक सकते हैं।" if hi
                              else "(stub) Rain is likely in 3-4 days, so you can hold off on irrigation."),
    }
    prices = [{"market": "Aminabad Mandi", "price_per_quintal": 2300, "date": today.isoformat()},
              {"market": "Naka Mandi", "price_per_quintal": 2350, "date": today.isoformat()},
              {"market": "Barabanki Mandi", "price_per_quintal": 2280, "date": (today - timedelta(days=1)).isoformat()}]
    mandi = {"commodity": "Wheat", "as_of": today.isoformat(), "cached": False, "prices": prices,
             "best_market": max(prices, key=lambda p: p["price_per_quintal"])["market"]}
    return ok({"user": {"name": user.name, "email": user.email, "picture": user.picture,
                        "preferred_language": user.preferred_language},
               "weather": weather, "mandi": mandi,
               "detections": [d.to_dict() for d in db.list_detections(uid, 20)]})


# Serve the frontend last so API routes win. /login.html, /index.html, /static/... all work.
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
