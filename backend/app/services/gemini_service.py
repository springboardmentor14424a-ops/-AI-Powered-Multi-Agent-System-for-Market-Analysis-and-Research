import os
import json
import logging
from typing import Optional, Dict, Any
from app.config import get_settings

logger = logging.getLogger(__name__)


def _get_api_key(override_key: Optional[str] = None) -> str:
    if override_key:
        return override_key.strip()
    settings = get_settings()
    return (settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY") or "").strip()


def generate_gemini_content(
    prompt: str,
    system_instruction: Optional[str] = None,
    api_key_override: Optional[str] = None,
) -> Optional[str]:
    """
    Calls Google Gemini API to generate analytical content.
    Returns generated text or None if API key is not configured or an error occurs.
    """
    api_key = _get_api_key(api_key_override)
    if not api_key:
        logger.info("GEMINI_API_KEY is not set. Using structured analytical fallback.")
        return None

    try:
        import google.generativeai as genai
        genai.configure(api_key=api_key)

        for model_name in ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash", "gemini-1.5-pro"]:
            try:
                model = genai.GenerativeModel(
                    model_name=model_name,
                    system_instruction=system_instruction if system_instruction else None
                )
                response = model.generate_content(prompt)
                if response and response.text:
                    return response.text.strip()
            except Exception as e:
                logger.warning(f"Gemini model {model_name} invocation failed: {e}")
                continue

        return None
    except Exception as exc:
        logger.error(f"Error calling Google Gemini API: {exc}")
        return None


def generate_gemini_json(
    prompt: str,
    system_instruction: Optional[str] = None,
    api_key_override: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Calls Google Gemini API requesting a JSON response and parses it safely.
    """
    api_key = _get_api_key(api_key_override)
    if not api_key:
        return None

    try:
        import google.generativeai as genai
        genai.configure(api_key=api_key)

        for model_name in ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash", "gemini-1.5-pro"]:
            try:
                model = genai.GenerativeModel(
                    model_name=model_name,
                    system_instruction=system_instruction if system_instruction else None,
                    generation_config={"response_mime_type": "application/json"},
                )
                response = model.generate_content(prompt)
                if response and response.text:
                    text = response.text.strip()
                    if text.startswith("```"):
                        text = text.strip("`").lstrip("json").strip()
                    return json.loads(text)
            except Exception as e:
                logger.warning(f"Gemini JSON model {model_name} failed: {e}")
                continue

        return None
    except Exception as exc:
        logger.error(f"Error calling Google Gemini JSON API: {exc}")
        return None
