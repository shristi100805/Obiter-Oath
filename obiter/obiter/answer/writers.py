"""Answer writers: functions ``prompt -> text`` backed by a model.

Keys come from the environment or the repository's .env file (see .env.example).
"""

from __future__ import annotations

import os
import time

from obiter.config import load_env

GEMINI_MODEL = "gemini-3.5-flash-lite"
# Errors worth waiting out: rate limits (429), an overloaded model (500, 503) and timeouts (504).
_RETRY_CODES = {429, 500, 503, 504}


class GaveUp(RuntimeError):
    """The model stayed busy past the retry budget."""


def with_retries(call, retryable, retries: int = 5, patience_s: float | None = None,
                 max_wait: float = 60, clock=time.monotonic, sleep=time.sleep):
    """Wrap ``call(prompt)`` so retryable errors are waited out with growing pauses.

    By default a call gives up after ``retries`` retries. With ``patience_s``, calls keep
    retrying (waits capped at ``max_wait``) until that many seconds have passed since the
    wrapper was made: one budget for a whole run, so a long outage ends the run cleanly
    instead of hanging it. Answers already cached are kept either way.
    """
    deadline = None if patience_s is None else clock() + patience_s

    def wrapped(prompt):
        attempt = 0
        while True:
            try:
                return call(prompt)
            except Exception as e:
                if not retryable(e):
                    raise
                wait = min(max_wait, 5 * 2**attempt)
                if deadline is None:
                    if attempt >= retries:
                        raise
                elif clock() + wait > deadline:
                    raise GaveUp(f"model still busy after {patience_s / 60:.0f} minutes: {e}") from e
                sleep(wait)
                attempt += 1

    return wrapped


def gemini_writer(model: str = GEMINI_MODEL, retries: int = 5, pause: float = 0.0, timeout_s: float = 90,
                  patience_s: float | None = None):
    """A writer that calls Gemini through Google AI Studio (needs GEMINI_API_KEY).

    ``pause`` waits that many seconds before each call, to stay under the free tier's
    requests-per-minute limit. Busy or rate-limited calls are retried with backoff;
    ``patience_s`` keeps retrying for up to that long in all (see ``with_retries``).
    """
    from google import genai
    from google.genai import errors, types

    load_env()
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set: put it in .env at the repository root")
    client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=int(timeout_s * 1000)))
    config = types.GenerateContentConfig(temperature=0.0)

    def call(prompt: str) -> str:
        if pause:
            time.sleep(pause)
        return client.models.generate_content(model=model, contents=prompt, config=config).text or ""

    write = with_retries(
        call,
        lambda e: isinstance(e, errors.APIError) and e.code in _RETRY_CODES,
        retries=retries,
        patience_s=patience_s,
        max_wait=300 if patience_s else 60,
    )
    write.model = model  # type: ignore[attr-defined]
    return write
