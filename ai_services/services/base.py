"""Glue used by every AI feature: throttle -> call -> log. Keeps each feature file short."""
from .. import safety
from . import gemini_client


def run_json(user, feature, system, prompt):
    """Throttled JSON call. Raises AIThrottled or an AIError subclass; the caller decides the fallback."""
    safety.check_throttle(user)
    data = gemini_client.generate_json(prompt, system + "\n\n" + safety.SAFETY_RULES)
    safety.log_request(user, feature, True)
    return data


def run_text(user, feature, system, prompt):
    safety.check_throttle(user)
    text = gemini_client.generate_text(prompt, system + "\n\n" + safety.SAFETY_RULES)
    safety.log_request(user, feature, True)
    return text


def clean_str(value, limit):
    """Coerce a model-provided value to a short plain string."""
    if value is None:
        return ""
    return " ".join(str(value).split())[:limit]
