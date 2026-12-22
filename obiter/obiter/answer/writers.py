"""Answer writers: functions ``prompt -> text`` backed by a model.

Keys come from the environment or the repository's .env file (see .env.example).
"""

from __future__ import annotations

import os
import time

from obiter.config import load_env

GEMINI_MODEL = "gemini-3.5-flash-lite"
# Errors worth waiting out: rate limits (429) and an overloaded model (500, 503).
_RETRY_CODES = {429, 500, 503}


def gemini_writer(model: str = GEMINI_MODEL, retries: int = 5, pause: float = 0.0, timeout_s: float = 90):
    """A writer that calls Gemini through Google AI Studio (needs GEMINI_API_KEY).

    ``pause`` waits that many seconds before each call, to stay under the free tier's
    requests-per-minute limit. Busy or rate-limited calls are retried with backoff.
    """
    from google import genai
    from google.genai import errors, types

    load_env()
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set: put it in .env at the repository root")
    client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=int(timeout_s * 1000)))
    config = types.GenerateContentConfig(temperature=0.0)

    def write(prompt: str) -> str:
        for attempt in range(retries + 1):
            if pause:
                time.sleep(pause)
            try:
                return client.models.generate_content(model=model, contents=prompt, config=config).text or ""
            except errors.APIError as e:
                if e.code not in _RETRY_CODES or attempt == retries:
                    raise
                time.sleep(min(60, 5 * 2**attempt))
        raise AssertionError("unreachable")

    write.model = model  # type: ignore[attr-defined]
    return write
