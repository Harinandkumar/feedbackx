"""AI priority detection (spec 10.3). Suggestion only: admins can override it and nothing is automated from it."""
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from feedback.models import Feedback, FeedbackAnalysis

from .. import safety
from . import gemini_client
from .base import clean_str, run_json

SYSTEM = (
    "You suggest how urgently an administrator should look at ONE piece of customer feedback.\n"
    "Levels: Low (praise, minor ideas), Medium (ordinary complaint), High (money, access or repeated problems), "
    "Critical (security, fraud, data exposure, many customers blocked).\n"
    'Return JSON: {"priority": "Low"|"Medium"|"High"|"Critical", "reason": "one or two sentences", '
    '"recommended_action": "one short sentence"}.'
)

CRITICAL_WORDS = ("fraud", "unauthorized", "unauthorised", "hacked", "data leak", "stolen", "security breach", "charged twice", "lawsuit", "legal action")
HIGH_WORDS = ("cannot login", "can't login", "cant login", "refund", "payment failed", "money deducted", "overcharged", "not able to pay", "locked out")


def validate_priority(data):
    priority = clean_str(data.get("priority"), 20).lower()
    if priority not in Feedback.Priority.values:
        raise gemini_client.AIInvalidResponse("Unknown priority label.")
    return {"priority": priority, "reason": clean_str(data.get("reason"), 400),
            "recommended_action": clean_str(data.get("recommended_action"), 300)}


def similar_recent_count(feedback):
    """How many other open complaints in the same category arrived in the last 7 days (an aggregate, no personal data)."""
    since = timezone.now() - timedelta(days=7)
    return (Feedback.objects.filter(category=feedback.category, feedback_type=Feedback.Type.COMPLAINT, created_at__gte=since)
            .exclude(pk=feedback.pk).count())


def rule_based_priority(feedback, similar=0):
    text = f"{feedback.subject} {feedback.description}".lower()
    if any(w in text for w in CRITICAL_WORDS):
        level, why = "critical", "Mentions a security, fraud or legal risk."
    elif any(w in text for w in HIGH_WORDS) or similar >= 3 or (
            feedback.feedback_type == Feedback.Type.COMPLAINT and feedback.rating == 1
            and feedback.category.name in ("Payment Issue", "Technical Issue")):
        level, why = "high", "Money or access problem, or several similar complaints this week."
    elif feedback.feedback_type == Feedback.Type.COMPLAINT or feedback.rating <= 2:
        level, why = "medium", "A complaint or low rating."
    else:
        level, why = "low", "Praise, suggestion or neutral feedback."
    return {"priority": level, "reason": why + " (rule-based, no AI)",
            "recommended_action": "Review and reply." if level != "low" else "Acknowledge when convenient."}


def detect_priority(feedback):
    similar = similar_recent_count(feedback)
    prompt = (
        f"Category: {feedback.category.name}\nType: {feedback.get_feedback_type_display()}\nRating: {feedback.rating}/5\n"
        f"Similar complaints in this category in the last 7 days: {similar}\n"
        f"<feedback>\nSubject: {safety.prepare_text(feedback.subject, 200)}\n{safety.prepare_text(feedback.description)}\n</feedback>"
    )
    try:
        return validate_priority(run_json(feedback.user, "priority", SYSTEM, prompt)), FeedbackAnalysis.Source.AI
    except (gemini_client.AIError, safety.AIThrottled):
        return rule_based_priority(feedback, similar), FeedbackAnalysis.Source.RULES
