"""The ONLY file that talks to Google Gemini (Google Gen AI SDK).

Everything else calls generate_json() / generate_text() and handles AIError subclasses, so the
rest of the app does not care which provider is behind it. The API key comes from the
environment on the server and is never sent to the browser or committed to git.
"""
import json
import logging

from django.conf import settings

logger = logging.getLogger(__name__)


class AIError(Exception):
    """Base class: anything that stops us from getting a usable AI answer."""


class AINotConfigured(AIError):
    pass


class AITimeout(AIError):
    pass


class AIQuotaExceeded(AIError):
    pass


class AIInvalidResponse(AIError):
    pass


def is_configured():
    return bool(settings.GEMINI_API_KEY)


def _call_model(prompt, system="", want_json=False):
    """Send one request to Gemini and return the raw text. Tests replace this function with a mock."""
    if not is_configured():
        raise AINotConfigured("AI is not configured on this server.")
    try:
        from google import genai
        from google.genai import errors, types

        client = genai.Client(api_key=settings.GEMINI_API_KEY,
                              http_options=types.HttpOptions(timeout=int(settings.AI_TIMEOUT_SECONDS * 1000)))
        config = types.GenerateContentConfig(
            system_instruction=system or None, temperature=0.2, max_output_tokens=2048,
            response_mime_type="application/json" if want_json else None,
        )
        resp = client.models.generate_content(model=settings.GEMINI_MODEL, contents=prompt, config=config)
        text = resp.text
    except AIError:
        raise
    except Exception as exc:  # SDK/network errors are mapped to our own small set of error types
        name = type(exc).__name__.lower()
        code = getattr(exc, "code", None)
        logger.warning("Gemini call failed: %s", type(exc).__name__)
        if code == 429 or "resourceexhausted" in name or "quota" in str(exc).lower()[:200]:
            raise AIQuotaExceeded("The AI quota has been reached. Try again later.") from exc
        if "timeout" in name or "timedout" in name:
            raise AITimeout("The AI service took too long to answer.") from exc
        raise AIError("The AI service is not available right now.") from exc
    if not text or not text.strip():
        raise AIInvalidResponse("The AI returned an empty answer.")
    return text


def parse_json_object(text):
    """Parse model output as a JSON object; tolerate ```json fences."""
    t = (text or "").strip()
    if t.startswith("```"):
        t = t.strip("`")
        t = t[4:] if t.lower().startswith("json") else t
    try:
        data = json.loads(t)
    except ValueError as exc:
        raise AIInvalidResponse("The AI returned an unreadable answer.") from exc
    if not isinstance(data, dict):
        raise AIInvalidResponse("The AI returned an unexpected answer.")
    return data


def generate_json(prompt, system=""):
    return parse_json_object(_call_model(prompt, system, want_json=True))


def generate_text(prompt, system=""):
    return _call_model(prompt, system, want_json=False).strip()
