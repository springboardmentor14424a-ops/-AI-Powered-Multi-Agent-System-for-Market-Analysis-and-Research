import os
import json
import logging
import threading
from typing import Optional, Dict, Any
from app.config import get_settings

logger = logging.getLogger(__name__)

# Thread-local tracker for per-research-task LLM usage & USD cost measurement
_usage_local = threading.local()

# Gemini 1.5/2.x Flash standard blended reference rates ($/1M tokens)
INPUT_COST_PER_1M = 0.10
OUTPUT_COST_PER_1M = 0.40


def reset_llm_usage_tracker() -> None:
    """Resets token and cost counters for the current research task thread."""
    _usage_local.llm_calls = 0
    _usage_local.input_tokens = 0
    _usage_local.output_tokens = 0


def get_llm_usage_snapshot() -> Dict[str, Any]:
    """Returns accumulated LLM calls, estimated tokens, and USD cost for the current task."""
    calls = getattr(_usage_local, "llm_calls", 0)
    in_tok = getattr(_usage_local, "input_tokens", 0)
    out_tok = getattr(_usage_local, "output_tokens", 0)
    cost = (in_tok / 1_000_000.0) * INPUT_COST_PER_1M + (out_tok / 1_000_000.0) * OUTPUT_COST_PER_1M
    return {
        "llm_calls": calls,
        "estimated_input_tokens": in_tok,
        "estimated_output_tokens": out_tok,
        "estimated_cost_usd": round(cost, 6),
    }


def _record_usage(prompt: str, response_text: str, response_obj: Any = None) -> None:
    calls = getattr(_usage_local, "llm_calls", 0) + 1
    in_tok = max(1, len(prompt) // 4)
    out_tok = max(1, len(response_text) // 4)

    # Prefer exact Gemini usage_metadata if available
    try:
        meta = getattr(response_obj, "usage_metadata", None)
        if meta is not None:
            in_tok = int(getattr(meta, "prompt_token_count", in_tok) or in_tok)
            out_tok = int(getattr(meta, "candidates_token_count", out_tok) or out_tok)
    except Exception:
        pass

    _usage_local.llm_calls = calls
    _usage_local.input_tokens = getattr(_usage_local, "input_tokens", 0) + in_tok
    _usage_local.output_tokens = getattr(_usage_local, "output_tokens", 0) + out_tok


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
                    system_instruction=system_instruction if system_instruction else None,
                )
                response = model.generate_content(prompt)
                if response and response.text:
                    txt = response.text.strip()
                    _record_usage(prompt, txt, response)
                    return txt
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
                    _record_usage(prompt, text, response)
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
