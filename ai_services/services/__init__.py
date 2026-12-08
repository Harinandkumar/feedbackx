"""AI services package. `analyze_feedback` is the entry point used when feedback is saved."""
from django.conf import settings

from feedback.models import Feedback, FeedbackAnalysis


def analyze_feedback(feedback):
    """Run sentiment + priority detection and store ONE FeedbackAnalysis row (updated on re-analysis).

    Both steps fall back to clearly labelled rules when AI is unavailable, so this never raises.
    It sets the *suggested* priority only; it never changes the status of the feedback.
    """
    from .priority_detector import detect_priority
    from .sentiment_analyzer import analyze_sentiment

    sentiment, s_source, model = analyze_sentiment(feedback)
    priority, p_source = detect_priority(feedback)
    used_ai = FeedbackAnalysis.Source.AI in (s_source, p_source)
    analysis, _ = FeedbackAnalysis.objects.update_or_create(feedback=feedback, defaults={
        "sentiment": sentiment["sentiment"], "confidence": sentiment["confidence"], "reason": sentiment["reason"],
        "priority": priority["priority"], "priority_explanation": priority["reason"],
        "recommended_action": priority["recommended_action"],
        "source": FeedbackAnalysis.Source.AI if used_ai else FeedbackAnalysis.Source.RULES,
        "model_name": settings.GEMINI_MODEL if used_ai else "", "reviewed_by": None, "reviewed_at": None,
    })
    # An admin's choice always wins over the AI suggestion. The flag is checked in the database
    # (not on the in-memory object) so a stale object can never overwrite an override.
    Feedback.objects.filter(pk=feedback.pk, priority_overridden=False).update(suggested_priority=priority["priority"])
    feedback.refresh_from_db(fields=["suggested_priority", "priority_overridden"])
    return analysis
