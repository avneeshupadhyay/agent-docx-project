"""llm_client.py — Gemini wrapper with retry + defensive JSON parsing."""
from __future__ import annotations
import json, os, re, time, logging
from typing import Any

logger = logging.getLogger("agent.llm")
MODEL_NAME = os.environ.get("GEMINI_MODEL", "gemini-1.5-flash")
MAX_RETRIES = 3
BASE_BACKOFF_SECONDS = 1.5


class LLMUnavailableError(RuntimeError):
    pass


def _get_client():
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise LLMUnavailableError("GEMINI_API_KEY not set in environment")
    import google.generativeai as genai
    genai.configure(api_key=api_key)
    return genai.GenerativeModel(MODEL_NAME)


def generate(prompt: str, temperature: float = 0.4) -> str:
    last_err = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            model = _get_client()
            resp = model.generate_content(prompt, generation_config={"temperature": temperature})
            text = (resp.text or "").strip()
            if not text:
                raise LLMUnavailableError("Empty response from model")
            return text
        except Exception as e:
            last_err = e
            logger.warning("Gemini call failed (attempt %s/%s): %s", attempt, MAX_RETRIES, e)
            if attempt < MAX_RETRIES:
                time.sleep(BASE_BACKOFF_SECONDS * attempt)
    raise LLMUnavailableError(f"Gemini unavailable after {MAX_RETRIES} attempts: {last_err}")


def _strip_code_fences(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(?:json)?", "", text).strip()
    text = re.sub(r"```$", "", text).strip()
    return text


def generate_json(prompt: str, temperature: float = 0.3) -> Any:
    raw = generate(prompt, temperature=temperature)
    cleaned = _strip_code_fences(raw)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"(\{.*\}|\[.*\])", cleaned, re.DOTALL)
        if match:
            return json.loads(match.group(1))
        raise