from pathlib import Path
from typing import Any

import anyio
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from agents.advisory import advisory_node
from agents.graph import run_cropsage
from agents.mcp_client import TOOL_SERVER_MAP, call_mcp_tool_sync
from agents.planner import planner_node
from agents.response import response_node
from agents.verifier import verifier_node
from backend.database.db import get_db
from backend.database.models import Detection, User
from backend.services.image_service import save_uploaded_image
from backend.utils.dependencies import get_current_user

router = APIRouter(
    prefix="/tools",
    tags=["MCP Tools & AI Agents"],
)

MODELS_DIR = Path(__file__).resolve().parents[2] / "ml" / "models"


class WeatherToolRequest(BaseModel):
    location: str = Field(min_length=1, max_length=120)
    days: int = Field(default=3, ge=1, le=7)


class MandiToolRequest(BaseModel):
    crop: str = Field(min_length=1, max_length=80)
    state: str = Field(min_length=1, max_length=80)
    district: str = Field(default="", max_length=80)


class NetReturnToolRequest(BaseModel):
    price: float = Field(ge=0)
    quantity: float = Field(gt=0)
    distance: float = Field(ge=0)
    rate: float = Field(ge=0)


class AdvisoryToolRequest(BaseModel):
    crop: str = Field(default="", max_length=80)
    disease: str = Field(default="", max_length=120)
    question: str = Field(min_length=1, max_length=1500)


class AgentRunRequest(BaseModel):
    step: str = Field(default="full", pattern="^(full|planner|advisory|verifier|response)$")
    user_query: str = Field(min_length=1, max_length=2000)
    crop: str | None = None
    location: str | None = None
    language: str = Field(default="en", max_length=10)
    plan: dict[str, Any] | None = None
    tool_results: dict[str, Any] | None = None
    draft_response: str | None = None
    verification: dict[str, Any] | None = None


@router.get("/list")
def list_tools_and_agents(current_user: User = Depends(get_current_user)):
    """Return catalog of all MCP tools and AI agents along with model readiness."""
    has_onnx = (MODELS_DIR / "best_model.onnx").is_file() and (MODELS_DIR / "model_meta.json").is_file()
    has_pt = (MODELS_DIR / "best_model.pt").is_file()
    return {
        "ok": True,
        "data": {
            "mcp_tools": [
                {
                    "name": "detect_disease",
                    "server": TOOL_SERVER_MAP["detect_disease"],
                    "endpoint": "/tools/disease",
                    "ready": has_onnx or has_pt,
                    "note": None if (has_onnx or has_pt) else "No trained model found in ml/models/",
                },
                {
                    "name": "search_advisory",
                    "server": TOOL_SERVER_MAP["search_advisory"],
                    "endpoint": "/tools/advisory",
                    "ready": True,
                    "note": None,
                },
                {
                    "name": "get_forecast",
                    "server": TOOL_SERVER_MAP["get_forecast"],
                    "endpoint": "/tools/weather",
                    "ready": True,
                    "note": None,
                },
                {
                    "name": "get_mandi_prices",
                    "server": TOOL_SERVER_MAP["get_mandi_prices"],
                    "endpoint": "/tools/mandi",
                    "ready": True,
                    "note": None,
                },
                {
                    "name": "estimate_net_return",
                    "server": TOOL_SERVER_MAP["estimate_net_return"],
                    "endpoint": "/tools/net-return",
                    "ready": True,
                    "note": None,
                },
            ],
            "agents": [
                {"name": "planner_node", "role": "Intent classification & MCP tool planning"},
                {"name": "advisory_node", "role": "Executes MCP tools & drafts grounded answer"},
                {"name": "verifier_node", "role": "Audits grounding, confidence & spraying safety"},
                {"name": "response_node", "role": "Polishes final farmer-facing response"},
                {"name": "run_cropsage", "role": "Full 4-agent pipeline (Planner -> Advisory -> Verifier -> Response)"},
            ],
        },
        "error": None,
    }


@router.post("/weather")
def tool_weather(
    req: WeatherToolRequest,
    current_user: User = Depends(get_current_user),
):
    return call_mcp_tool_sync("get_forecast", {"location": req.location.strip(), "days": req.days})


@router.post("/mandi")
def tool_mandi(
    req: MandiToolRequest,
    current_user: User = Depends(get_current_user),
):
    return call_mcp_tool_sync(
        "get_mandi_prices",
        {
            "crop": req.crop.strip(),
            "state": req.state.strip(),
            "district": req.district.strip(),
        },
    )


@router.post("/net-return")
def tool_net_return(
    req: NetReturnToolRequest,
    current_user: User = Depends(get_current_user),
):
    return call_mcp_tool_sync(
        "estimate_net_return",
        {
            "price": req.price,
            "quantity": req.quantity,
            "distance": req.distance,
            "rate": req.rate,
        },
    )


@router.post("/advisory")
def tool_advisory(
    req: AdvisoryToolRequest,
    current_user: User = Depends(get_current_user),
):
    return call_mcp_tool_sync(
        "search_advisory",
        {
            "crop": req.crop.strip(),
            "disease": req.disease.strip(),
            "question": req.question.strip(),
        },
    )


@router.post("/disease")
async def tool_disease(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        saved = await save_uploaded_image(file)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        await file.close()

    res = await anyio.to_thread.run_sync(
        call_mcp_tool_sync,
        "detect_disease",
        {"image_path": saved["image_path"]},
    )

    if res.get("ok") and res.get("data"):
        d = res["data"]
        detection = Detection(
            user_id=current_user.id,
            image_path=saved["image_path"],
            crop_name=d.get("crop"),
            disease_name=d.get("disease"),
            confidence=str(d.get("confidence")) if d.get("confidence") is not None else None,
        )
        db.add(detection)
        db.commit()
        db.refresh(detection)
        res["data"]["detection_id"] = detection.id

    return res


@router.post("/agent/run")
def tool_run_agent(
    req: AgentRunRequest,
    current_user: User = Depends(get_current_user),
):
    """Run either the full 4-agent pipeline or an individual agent node."""
    state: dict[str, Any] = {
        "user_query": req.user_query.strip(),
        "crop": req.crop,
        "location": req.location,
        "language": req.language,
    }
    if req.plan is not None:
        state["plan"] = req.plan
    if req.tool_results is not None:
        state["tool_results"] = req.tool_results
    if req.draft_response is not None:
        state["draft_response"] = req.draft_response
    if req.verification is not None:
        state["verification"] = req.verification

    try:
        if req.step == "full":
            result = run_cropsage(
                user_query=state["user_query"],
                crop=req.crop,
                location=req.location,
                language=req.language,
            )
            return {"ok": True, "data": result, "error": None}

        if req.step == "planner":
            out = planner_node(state)
            return {"ok": True, "data": out, "error": None}

        if req.step == "advisory":
            if "plan" not in state:
                state.update(planner_node(state))
            out = advisory_node(state)
            return {"ok": True, "data": {**state, **out}, "error": None}

        if req.step == "verifier":
            if "draft_response" not in state:
                if "plan" not in state:
                    state.update(planner_node(state))
                state.update(advisory_node(state))
            out = verifier_node(state)
            return {"ok": True, "data": {**state, **out}, "error": None}

        if req.step == "response":
            if "draft_response" not in state:
                if "plan" not in state:
                    state.update(planner_node(state))
                state.update(advisory_node(state))
            if "verification" not in state:
                state.update(verifier_node(state))
            out = response_node(state)
            return {"ok": True, "data": {**state, **out}, "error": None}

        raise HTTPException(status_code=400, detail=f"Unknown agent step: {req.step}")
    except HTTPException:
        raise
    except Exception as exc:
        return {"ok": False, "data": None, "error": str(exc)}

