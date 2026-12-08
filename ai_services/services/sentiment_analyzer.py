"""AI sentiment analysis (spec 10.1) with validation and a clearly labelled rule-based fallback."""
from django.conf import settings

from feedback.models import FeedbackAnalysis

from .. import safety
from . import gemini_client
from .base import clean_str, run_json

SYSTEM = (
    "You classify the sentiment of ONE piece of customer feedback.\n"
    'Return a JSON object: {"sentiment": "Positive" | "Negative" | "Neutral", "confidence": number between 0 and 1, '
    '"reason": "one short sentence"}.'
)

NEGATIVE_WORDS = ("not working", "doesn't work", "does not work", "terrible", "worst", "bad", "slow", "failed", "failure", "error",
                  "broken", "refund", "angry", "disappointed", "poor", "rude", "delay", "waste", "unacceptable", "problem", "issue")
POSITIVE_WORDS = ("excellent", "great", "good", "love", "amazing", "fast", "helpful", "thank", "happy", "perfect", "satisfied", "awesome")


def validate_sentiment(data):
    """Check the model's JSON. Raises AIInvalidResponse when it does not match the schema."""
    sentiment = clean_str(data.get("sentiment"), 20).lower()
    if sentiment not in FeedbackAnalysis.Sentiment.values:
        raise gemini_client.AIInvalidResponse("Unknown sentiment label.")
    try:
        confidence = float(data.get("confidence"))
    except (TypeError, ValueError) as exc:
        raise gemini_client.AIInvalidResponse("Confidence is not a number.") from exc
    if not 0 <= confidence <= 1:
        raise gemini_client.AIInvalidResponse("Confidence is outside 0-1.")
    return {"sentiment": sentiment, "confidence": round(confidence, 2), "reason": clean_str(data.get("reason"), 300)}


def rule_based_sentiment(feedback):
    """Fallback: the rating decides, with a small text hint for rating 3. Labelled 'rules', never 'AI'."""
    text = f"{feedback.subject} {feedback.description}".lower()
    if feedback.rating >= 4:
        label, reason = "positive", f"Rated {feedback.rating}/5."
    elif feedback.rating <= 2:
        label, reason = "negative", f"Rated {feedback.rating}/5."
    else:
        neg = sum(w in text for w in NEGATIVE_WORDS)
        pos = sum(w in text for w in POSITIVE_WORDS)
        label = "negative" if neg > pos else "positive" if pos > neg else "neutral"
        reason = "Rated 3/5; wording used as a tie-breaker."
    return {"sentiment": label, "confidence": 0.5, "reason": reason + " (rule-based, no AI)"}


def analyze_sentiment(feedback):
    """Return (result_dict, source, model_name). Never raises: falls back to rules on any AI problem."""
    prompt = (
        f"Category: {feedback.category.name}\nType: {feedback.get_feedback_type_display()}\nRating given: {feedback.rating}/5\n"
        f"<feedback>\nSubject: {safety.prepare_text(feedback.subject, 200)}\n{safety.prepare_text(feedback.description)}\n</feedback>"
    )
    try:
        result = validate_sentiment(run_json(feedback.user, "sentiment", SYSTEM, prompt))
        return result, FeedbackAnalysis.Source.AI, settings.GEMINI_MODEL
    except (gemini_client.AIError, safety.AIThrottled):
        return rule_based_sentiment(feedback), FeedbackAnalysis.Source.RULES, ""
