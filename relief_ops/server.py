"""FastAPI server exposing the relief ops API and built React frontend."""

from __future__ import annotations

from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .pipeline import process_text
from .reader import MODEL_CATALOG
from .storage import DEFAULT_STATE_PATH, format_export_text, load_state, save_state
from .models import SystemState

app = FastAPI(title="HackShpere Relief Ops Command Center")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class RunRequest(BaseModel):
    text: str
    reset: bool = False
    model: str = "auto"


@app.get("/api/models")
def get_models() -> list[dict[str, str]]:
    return MODEL_CATALOG


@app.get("/api/state")
def get_state() -> SystemState:
    return load_state(DEFAULT_STATE_PATH)


@app.post("/api/run")
def run_messages(req: RunRequest) -> SystemState:
    if not req.text.strip():
        raise HTTPException(status_code=400, detail="Message text cannot be empty.")
    return process_text(raw_text=req.text, reset=req.reset, model_name=req.model)


@app.post("/api/reset")
def reset_state() -> SystemState:
    empty = SystemState()
    save_state(empty, DEFAULT_STATE_PATH)
    return empty


@app.get("/api/export", response_class=PlainTextResponse)
def export_text() -> str:
    state = load_state(DEFAULT_STATE_PATH)
    return format_export_text(state)


FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
