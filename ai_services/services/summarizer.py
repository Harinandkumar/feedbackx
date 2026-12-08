"""AI summarization of admin-selected feedback (spec 10.2). Capped at AI_MAX_RECORDS records per request."""
from collections import Counter

from django.conf import settings
from django.db.models import Avg

from .. import safety
from . import gemini_client
from .base import clean_str, run_json

SYSTEM = (
    "You summarise a batch of customer feedback records for an administrator. Use ONLY the records given.\n"
    'Return JSON with these keys: "summary" (2-3 sentences), "common_complaints" (list of short strings), '
    '"appreciated" (list), "suggestions" (list), "recurring_problems" (list), "improvement_areas" (list), '
    '"overall_sentiment" ("Positive"|"Negative"|"Neutral"|"Mixed"). Each list has at most 5 items. Use an empty list if there is nothing.'
)
LIST_KEYS = ["common_complaints", "appreciated", "suggestions", "recurring_problems", "improvement_areas"]


def select_records(queryset):
    """Return (records, total_selected). Never more than AI_MAX_RECORDS records go to the LLM."""
    qs = queryset.select_related("category", "analysis").order_by("-created_at")
    total = qs.count()
    return list(qs[: settings.AI_MAX_RECORDS]), total


def meta_for(records, total):
    dates = [r.created_at.date() for r in records]
    return {"record_count": len(records), "total_selected": total, "truncated": total > len(records),
            "date_from": min(dates) if dates else None, "date_to": max(dates) if dates else None}


def validate_summary(data):
    out = {"summary": clean_str(data.get("summary"), 800)}
    if not out["summary"]:
        raise gemini_client.AIInvalidResponse("Summary is empty.")
    for key in LIST_KEYS:
        items = data.get(key) or []
        if not isinstance(items, list):
            raise gemini_client.AIInvalidResponse(f"{key} is not a list.")
        out[key] = [clean_str(i, 200) for i in items[:5] if clean_str(i, 200)]
    sentiment = clean_str(data.get("overall_sentiment"), 20).title()
    out["overall_sentiment"] = sentiment if sentiment in ("Positive", "Negative", "Neutral", "Mixed") else "Mixed"
    return out


def rule_based_summary(records):
    """Fallback: plain statistics about the selected records. Says clearly that it is not AI."""
    n = len(records)
    avg = sum(r.rating for r in records) / n if n else 0
    cats = Counter(r.category.name for r in records).most_common(3)
    sents = Counter(getattr(getattr(r, "analysis", None), "sentiment", "unknown") for r in records)
    top_neg = Counter(r.category.name for r in records if r.rating <= 2).most_common(3)
    text = (f"{n} feedback records, average rating {avg:.1f}/5. Most common categories: "
            + (", ".join(f"{c} ({k})" for c, k in cats) or "none") + ". "
            f"Sentiment: {sents.get('positive', 0)} positive, {sents.get('negative', 0)} negative, {sents.get('neutral', 0)} neutral.")
    return {"summary": text + " (Statistics only: AI summary unavailable.)",
            "common_complaints": [f"{c}: {k} low-rated" for c, k in top_neg], "appreciated": [], "suggestions": [],
            "recurring_problems": [], "improvement_areas": [c for c, _ in top_neg],
            "overall_sentiment": "Negative" if avg < 2.5 else "Positive" if avg >= 3.8 else "Mixed"}


def summarize(queryset, user):
    """Return (result, meta, used_ai, notice)."""
    records, total = select_records(queryset)
    meta = meta_for(records, total)
    if not records:
        return None, meta, False, "No feedback records were selected."
    lines = []
    for i, r in enumerate(records, 1):
        lines.append(f"[{i}] category={r.category.name}; type={r.feedback_type}; rating={r.rating}; "
                     f"text={safety.prepare_text(r.subject, 120)} - {safety.prepare_text(r.description, 400)}")
    prompt = f"Records: {len(records)}\n<data>\n" + "\n".join(lines) + "\n</data>"
    try:
        return validate_summary(run_json(user, "summary", SYSTEM, prompt)), meta, True, ""
    except gemini_client.AINotConfigured:
        return rule_based_summary(records), meta, False, "AI is not configured, so this is a statistics-only summary."
    except safety.AIThrottled as exc:
        return rule_based_summary(records), meta, False, str(exc) + " Showing statistics only."
    except gemini_client.AIError as exc:
        return rule_based_summary(records), meta, False, f"AI problem ({exc}) Showing statistics only."
