"""Supabase PostgREST database access layer for LeadPilot."""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import urlparse

import httpx
from dotenv import load_dotenv

LEADS_TABLE = "leads"
REQUEST_TIMEOUT = 15.0


class DatabaseConfigError(RuntimeError):
    """Raised when Supabase environment credentials are missing."""


def normalize_supabase_url(raw_url: str) -> str:
    """Normalize a Supabase project URL (including pasted dashboard URLs)."""
    cleaned = raw_url.strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.hostname == "supabase.com" and "/dashboard/project/" in parsed.path:
        project_ref = parsed.path.split("/dashboard/project/")[-1].strip("/").split("/")[0]
        if project_ref:
            return f"https://{project_ref}.supabase.co"
    return cleaned


def _get_config() -> tuple[str, str]:
    load_dotenv()
    raw_url = os.getenv("SUPABASE_URL", "").strip()
    key = os.getenv("SUPABASE_SECRET_KEY", "").strip()
    if not raw_url or not key:
        raise DatabaseConfigError(
            "SUPABASE_URL and SUPABASE_SECRET_KEY must be set in .env."
        )
    return normalize_supabase_url(raw_url), key


def _headers(api_key: str, prefer: str | None = None) -> dict[str, str]:
    headers = {
        "apikey": api_key,
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    if prefer:
        headers["Prefer"] = prefer
    return headers


def _request(
    method: str,
    params: dict[str, str] | None = None,
    json_body: dict[str, Any] | None = None,
    prefer: str | None = None,
) -> list[dict[str, Any]]:
    base_url, api_key = _get_config()
    endpoint = f"{base_url}/rest/v1/{LEADS_TABLE}"
    response = httpx.request(
        method=method,
        url=endpoint,
        params=params,
        json=json_body,
        headers=_headers(api_key, prefer=prefer),
        timeout=REQUEST_TIMEOUT,
    )
    if response.status_code >= 400:
        raise RuntimeError(
            f"Supabase REST error {response.status_code}: {response.text}"
        )
    if not response.text.strip():
        return []
    data = response.json()
    return data if isinstance(data, list) else [data]


def create_lead(lead_data: dict[str, Any]) -> dict[str, Any]:
    """Insert a new scored lead into Supabase and return the stored record."""
    rows = _request(
        method="POST",
        json_body=lead_data,
        prefer="return=representation",
    )
    if not rows:
        raise RuntimeError("Supabase insert returned no record.")
    return rows[0]


def list_leads(limit: int | None = None) -> list[dict[str, Any]]:
    """Fetch leads ordered by highest score first, then newest first."""
    params: dict[str, str] = {
        "select": "*",
        "order": "score.desc.nullslast,created_at.desc",
    }
    if limit is not None and limit > 0:
        params["limit"] = str(limit)
    return _request(method="GET", params=params)


def get_lead(lead_id: str) -> dict[str, Any] | None:
    """Fetch a single lead by UUID, or None if not found."""
    rows = _request(
        method="GET",
        params={"select": "*", "id": f"eq.{lead_id}", "limit": "1"},
    )
    return rows[0] if rows else None


def update_lead(lead_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
    """Update fields on a lead row and return the updated record, or None if missing."""
    rows = _request(
        method="PATCH",
        params={"id": f"eq.{lead_id}"},
        json_body=updates,
        prefer="return=representation",
    )
    return rows[0] if rows else None


def delete_lead(lead_id: str) -> None:
    """Delete a lead row by UUID (used for test cleanup)."""
    _request(method="DELETE", params={"id": f"eq.{lead_id}"})
