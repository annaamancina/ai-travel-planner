import os
import time
from typing import TypeVar

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel

# Public Gemini API model (fast, free-tier friendly, great at structured JSON)
DEFAULT_MODEL = "gemini-3.5-flash-lite"

T = TypeVar("T", bound=BaseModel)


def get_api_key() -> str:
    """Load GEMINI_API_KEY from the local .env file (if present)."""
    load_dotenv(override=True)
    return os.getenv("GEMINI_API_KEY", "").strip()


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
    model_name = os.getenv("GEMINI_MODEL", DEFAULT_MODEL)

    # Automatic retry with backoff for temporary 503 / 429 server spikes
    last_error: Exception | None = None
    for attempt in range(3):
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
            if ("503" in err_text or "UNAVAILABLE" in err_text or "429" in err_text) and attempt < 2:
                time.sleep(2 * (attempt + 1))  # Wait 2s, then 4s before retrying
                continue
            raise

    raise RuntimeError(f"Gemini request failed after retries: {last_error}")
