"""Gemini follow-up message generator with deterministic template fallback."""

from __future__ import annotations

import logging
import os
from typing import Any

from dotenv import load_dotenv
from google import genai

logger = logging.getLogger(__name__)

LANGUAGE_PROMPTS = {
    "english": "English",
    "tamil": "Tamil",
    "tanglish": "Tanglish (Tamil written in English script)",
}

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"


def normalize_language(language: str | None) -> str:
    """Normalize supported language parameter, defaulting to tanglish."""
    key = (language or "tanglish").strip().lower()
    if key in LANGUAGE_PROMPTS:
        return key
    return "tanglish"


def _first_name(full_name: str | None) -> str:
    parts = (full_name or "").strip().split()
    return parts[0] if parts else "there"


def _fallback_message(first_name: str, course: str, language: str) -> str:
    """Return a safe, concise fallback WhatsApp message under 60 words."""
    if language == "tamil":
        return (
            f"வணக்கம் {first_name}, {course} பயிற்சி குறித்து நீங்கள் விசாரித்ததற்கு நன்றி. "
            "உங்கள் கற்றல் தேவைக்கு ஏற்ப சரியான வழிகாட்டுதலைப் பகிர விரும்புகிறோம். "
            "பேச உங்களுக்கு இன்று எப்போது வசதியாக இருக்கும்?"
        )
    if language == "english":
        return (
            f"Hi {first_name}, thank you for enquiring about our {course} course. "
            "We would love to share the syllabus details and help you pick the right batch. "
            "What time today works best for a quick 5-minute call?"
        )
    return (
        f"Vanakkam {first_name}! {course} course pathi enquire pannadhuku romba nandri. "
        "Course syllabus matrum details-a ungaluku share panna virumburen. "
        "Iniku eppo oru 5-minute call pesa ungaluku comfortable-a irukum?"
    )


def build_prompt(
    name: str,
    course: str | None,
    label: str | None,
    language: str = "tanglish",
) -> str:
    """Construct the Gemini prompt without any phone number or PII beyond first name."""
    norm_lang = normalize_language(language)
    first_name = _first_name(name)
    course_name = (course or "our coaching program").strip() or "our coaching program"
    lead_level = (label or "Warm").strip() or "Warm"
    language_instruction = LANGUAGE_PROMPTS[norm_lang]

    return (
        "You are an admission counsellor at a coaching centre.\n"
        f"Write a WhatsApp follow-up in {language_instruction}, under 60 words.\n"
        f"Student first name: {first_name}. Course: {course_name}. Lead level: {lead_level}.\n"
        "Use the lead level only to adjust your enthusiasm; never mention the score or lead level to the student.\n"
        "Do not invent fees, discounts, dates, seat scarcity, or placement promises.\n"
        "End with one simple question."
    )


def generate_followup_message(
    name: str,
    course: str | None,
    label: str | None,
    language: str = "tanglish",
) -> dict[str, Any]:
    """Generate a WhatsApp follow-up via Gemini, falling back to a template on failure."""
    load_dotenv()
    norm_lang = normalize_language(language)
    first_name = _first_name(name)
    course_name = (course or "coaching").strip() or "coaching"

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model_name = os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_GEMINI_MODEL
    prompt = build_prompt(name=name, course=course_name, label=label, language=norm_lang)

    if not api_key:
        return {
            "message": _fallback_message(first_name, course_name, norm_lang),
            "language": norm_lang,
            "source": "fallback",
        }

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(model=model_name, contents=prompt)
        text = (getattr(response, "text", None) or "").strip()
        if not text:
            raise ValueError("Empty response from Gemini API.")
        return {
            "message": text,
            "language": norm_lang,
            "source": "gemini",
        }
    except Exception as exc:
        logger.warning("Gemini generation failed (%s); using fallback template.", exc)
        return {
            "message": _fallback_message(first_name, course_name, norm_lang),
            "language": norm_lang,
            "source": "fallback",
        }
