"""AI improvement suggestions grounded in real feedback patterns (spec 10.6)."""
from collections import Counter

from .. import safety
from . import gemini_client
from .base import clean_str, run_json
from .summarizer import meta_for, select_records

SYSTEM = (
    "You suggest concrete improvements for an organisation based ONLY on the feedback statistics and records provided.\n"
    'Return JSON: {"suggestions": [{"title": "short action", "based_on": "which data supports it"}]} with 3 to 5 items.'
)


def validate_suggestions(data):
    items = data.get("suggestions")
    if not isinstance(items, list) or not items:
        raise gemini_client.AIInvalidResponse("No suggestions returned.")
    out = []
    for it in items[:5]:
        if isinstance(it, dict) and clean_str(it.get("title"), 160):
            out.append({"title": clean_str(it["title"], 160), "based_on": clean_str(it.get("based_on"), 250)})
    if not out:
        raise gemini_client.AIInvalidResponse("Suggestions were malformed.")
    return out


def rule_based_suggestions(records):
    bad = Counter(r.category.name for r in records if r.rating <= 2)
    out = [{"title": f"Review the '{c}' area", "based_on": f"{n} low-rated (1-2 stars) feedback records in this category"} for c, n in bad.most_common(3)]
    return out or [{"title": "Keep monitoring feedback", "based_on": "No low-rated clusters were found in the selected records"}]


def suggest(queryset, user):
    """Return (suggestions, meta, used_ai, notice)."""
    records, total = select_records(queryset)
    meta = meta_for(records, total)
    if not records:
        return [], meta, False, "No feedback in this range."
    by_cat = Counter(r.category.name for r in records)
    low = Counter(r.category.name for r in records if r.rating <= 2)
    lines = [f"- {r.category.name} ({r.rating}/5): {safety.prepare_text(r.subject, 100)} - {safety.prepare_text(r.description, 250)}"
             for r in records if r.rating <= 3][:15]
    prompt = (f"Records analysed: {len(records)}\nBy category: {dict(by_cat)}\nLow-rated (1-2) by category: {dict(low)}\n"
              "<data>\n" + "\n".join(lines) + "\n</data>")
    try:
        return validate_suggestions(run_json(user, "improvements", SYSTEM, prompt)), meta, True, ""
    except gemini_client.AINotConfigured:
        return rule_based_suggestions(records), meta, False, "AI is not configured; suggestions come from simple counts."
    except safety.AIThrottled as exc:
        return rule_based_suggestions(records), meta, False, str(exc)
    except gemini_client.AIError as exc:
        return rule_based_suggestions(records), meta, False, f"AI problem ({clean_str(exc, 100)}) Using simple counts."
