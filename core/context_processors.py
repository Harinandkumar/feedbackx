from django.conf import settings


def site(request):
    """Variables available in every template."""
    return {"SITE_NAME": "FeedBackX", "TAGLINE": "Listen. Analyze. Improve.", "AI_ENABLED": bool(settings.GEMINI_API_KEY)}
