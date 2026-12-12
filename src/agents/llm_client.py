import os
import time
from typing import TypeVar

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel

# Public Gemini API model chain: if the primary model has a 503 traffic spike,
# automatically fall back to the next healthy Flash model!
DEFAULT_MODEL = "gemini-3.5-flash-lite"
FALLBACK_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.6-flash",
    "gemini-3.1-flash-lite",
]

T = TypeVar("T", bound=BaseModel)


def get_api_key() -> str:
    """Load GEMINI_API_KEY from local .env or Streamlit Cloud st.secrets."""
    load_dotenv(override=True)
    env_key = os.getenv("GEMINI_API_KEY", "").strip()
    if env_key and env_key != "your_api_key_here":
        return env_key
    try:
        import streamlit as st

        secret_key = str(st.secrets.get("GEMINI_API_KEY", "")).strip()
        if secret_key:
            return secret_key
    except Exception:
        pass
    return env_key


def has_valid_api_key() -> bool:
    """Return True when the user has configured a real Gemini API key."""
    key = get_api_key()
    return bool(key) and key != "your_api_key_here"


def generate_structured(
    prompt: str,
    response_model: type[T],
    temperature: float = 0.7,
) -> T:
    """Call Gemini and force the response to match a Pydantic model schema."""
    api_key = get_api_key()
    if not has_valid_api_key():
        raise RuntimeError(
            "GEMINI_API_KEY is missing. Please add your key to the .env file."
        )

    client = genai.Client(api_key=api_key)
    primary = os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
    models_to_try = [primary] + [m for m in FALLBACK_MODELS if m != primary]

    # Try each model in the fallback chain (with a short retry on transient 503/429 spikes)
    last_error: Exception | None = None
    for model_name in models_to_try:
        for attempt in range(2):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=response_model,
                        temperature=temperature,
                    ),
                )
                return response_model.model_validate_json(response.text)
            except Exception as exc:
                last_error = exc
                err_text = str(exc)
                is_transient = (
                    "503" in err_text
                    or "UNAVAILABLE" in err_text
                    or "429" in err_text
                    or "RESOURCE_EXHAUSTED" in err_text
                    or "404" in err_text
                )
                if is_transient:
                    if attempt == 0 and ("503" in err_text or "UNAVAILABLE" in err_text):
                        time.sleep(1.5)
                        continue
                    # Move immediately to the next fallback model
                    break
                raise

    raise RuntimeError(
        f"All Gemini fallback models are temporarily busy. Please try again in a few seconds. Last error: {last_error}"
    )
