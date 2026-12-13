"""FastAPI application for LeadPilot."""

from __future__ import annotations

import hmac
import json
import os
import re
from pathlib import Path
from typing import Any, Literal

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from backend import db
from backend.gemini import generate_followup_message
from backend.scoring import score_lead

load_dotenv()

ROOT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT_DIR / "frontend"
METADATA_PATH = ROOT_DIR / "ml" / "metadata.json"

VALID_STATUSES = {"new", "contacted", "enrolled", "closed"}
PHONE_DIGIT_RE = re.compile(r"^\+?\d{10,15}$")

app = FastAPI(title="LeadPilot API", version="1.0.0")


class LeadCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    phone: str = Field(..., min_length=1, max_length=30)
    course: str | None = Field(default=None, max_length=120)
    occupation: str | None = Field(default=None, max_length=120)
    lead_source: str | None = Field(default=None, max_length=120)
    total_visits: int = Field(default=1, ge=0, le=10000)
    time_spent: int = Field(default=0, ge=0, le=86400)
    pages_per_visit: float = Field(default=1.0, ge=0.0, le=1000.0)
    consent: bool

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Name is required.")
        return cleaned

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        compact = re.sub(r"[\s\-()]+", "", value.strip())
        if not PHONE_DIGIT_RE.match(compact):
            raise ValueError("Phone number must contain 10 to 15 digits.")
        return compact

    @field_validator("consent")
    @classmethod
    def validate_consent(cls, value: bool) -> bool:
        if value is not True:
            raise ValueError("Consent is required to submit an enquiry.")
        return value


class LeadStatusUpdate(BaseModel):
    status: str = Field(..., min_length=1, max_length=40)

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if cleaned not in VALID_STATUSES:
            raise ValueError(
                f"Status must be one of: {', '.join(sorted(VALID_STATUSES))}."
            )
        return cleaned


def require_admin_key(
    x_admin_key: str | None = Header(default=None, alias="x-admin-key"),
) -> str:
    """Verify the admin API key from the x-admin-key request header."""
    load_dotenv()
    expected = os.getenv("ADMIN_KEY", "").strip()
    provided = (x_admin_key or "").strip()
    if not expected or not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing admin key.",
        )
    return provided


def _handle_db_error(exc: Exception) -> HTTPException:
    if isinstance(exc, db.DatabaseConfigError):
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        )
    return HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail=f"Database error: {exc}",
    )


@app.api_route("/api/health", methods=["GET", "HEAD"])
def health_check() -> dict[str, str]:
    """Liveness check endpoint."""
    return {"status": "ok"}


@app.get("/api/meta")
def get_metadata() -> dict[str, Any]:
    """Expose ML dropdown categories and evaluation metrics."""
    if not METADATA_PATH.exists():
        raise HTTPException(status_code=404, detail="Model metadata not found.")
    return json.loads(METADATA_PATH.read_text(encoding="utf-8"))


@app.post("/api/leads", status_code=status.HTTP_201_CREATED)
def submit_lead(payload: LeadCreate) -> dict[str, Any]:
    """Score a new enquiry with ML and store it in Supabase."""
    try:
        scoring_result = score_lead(
            lead_source=payload.lead_source,
            occupation=payload.occupation,
            total_visits=payload.total_visits,
            time_spent=payload.time_spent,
            pages_per_visit=payload.pages_per_visit,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Lead scoring error: {exc}",
        ) from exc

    record = {
        "name": payload.name,
        "phone": payload.phone,
        "course": (payload.course or "").strip() or None,
        "occupation": (payload.occupation or "").strip() or "Unknown",
        "lead_source": (payload.lead_source or "").strip() or "Unknown",
        "total_visits": payload.total_visits,
        "time_spent": payload.time_spent,
        "pages_per_visit": payload.pages_per_visit,
        "consent": payload.consent,
        "score": scoring_result["score"],
        "label": scoring_result["label"],
        "reasons": scoring_result["reasons"],
        "status": "new",
    }

    try:
        saved = db.create_lead(record)
    except Exception as exc:
        raise _handle_db_error(exc) from exc

    return saved


@app.get("/api/leads")
def get_leads(
    limit: int | None = Query(default=None, ge=1, le=200),
    _: str = Depends(require_admin_key),
) -> list[dict[str, Any]]:
    """List leads ordered by highest score first (admin only)."""
    try:
        return db.list_leads(limit=limit)
    except Exception as exc:
        raise _handle_db_error(exc) from exc


@app.post("/api/leads/{lead_id}/message")
def create_lead_message(
    lead_id: str,
    lang: Literal["english", "tamil", "tanglish"] = Query(default="tanglish"),
    _: str = Depends(require_admin_key),
) -> dict[str, Any]:
    """Generate and persist a follow-up message for a lead (admin only)."""
    try:
        lead = db.get_lead(lead_id)
    except Exception as exc:
        raise _handle_db_error(exc) from exc

    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found.")

    generated = generate_followup_message(
        name=lead.get("name", ""),
        course=lead.get("course"),
        label=lead.get("label"),
        language=lang,
    )

    try:
        updated = db.update_lead(lead_id, {"message": generated["message"]})
    except Exception as exc:
        raise _handle_db_error(exc) from exc

    if not updated:
        raise HTTPException(status_code=404, detail="Lead not found.")

    return {
        "lead": updated,
        "message": generated["message"],
        "language": generated["language"],
        "source": generated["source"],
    }


@app.patch("/api/leads/{lead_id}")
def patch_lead_status(
    lead_id: str,
    payload: LeadStatusUpdate,
    _: str = Depends(require_admin_key),
) -> dict[str, Any]:
    """Update the follow-up status of a lead (admin only)."""
    try:
        updated = db.update_lead(lead_id, {"status": payload.status})
    except Exception as exc:
        raise _handle_db_error(exc) from exc

    if not updated:
        raise HTTPException(status_code=404, detail="Lead not found.")
    return updated


FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<rect width="64" height="64" rx="14" fill="#2563eb"/>'
    '<path d="M20 18h8v20h16v8H20z" fill="#ffffff"/>'
    "</svg>"
)

if FRONTEND_DIR.exists():
    @app.api_route("/favicon.ico", methods=["GET", "HEAD"], include_in_schema=False)
    def serve_favicon() -> Response:
        return Response(content=FAVICON_SVG, media_type="image/svg+xml")

    @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    def serve_enquiry_page() -> FileResponse:
        return FileResponse(FRONTEND_DIR / "index.html")

    @app.api_route("/dashboard", methods=["GET", "HEAD"], include_in_schema=False)
    @app.api_route("/dashboard/", methods=["GET", "HEAD"], include_in_schema=False)
    @app.api_route("/dashboard.html", methods=["GET", "HEAD"], include_in_schema=False)
    def serve_dashboard_page() -> FileResponse:
        return FileResponse(FRONTEND_DIR / "dashboard.html")

    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR)), name="frontend")
