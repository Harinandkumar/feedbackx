"""AI Feedback Assistant for administrators (spec 10.5).

Safety design (this is the part to explain in an interview):
1. The question is mapped to ONE operation from a fixed list (OPERATIONS). The LLM never writes SQL.
2. Each operation is a hand-written Django ORM query that returns small aggregated numbers.
3. Only those aggregates (plus a few redacted subject lines) go to Gemini, which just explains them.
4. The answer always shows the date range and record count that were analysed.
"""
import json
from datetime import timedelta

from django.db.models import Avg, Count, Q
from django.utils import timezone

from feedback.models import Feedback

from .. import safety
from . import gemini_client
from .base import clean_str, run_json, run_text

EXPLAIN_SYSTEM = (
    "You are an analytics assistant for a feedback system. Answer the administrator's question using ONLY the JSON in <data>. "
    "Quote numbers exactly as given; never invent numbers or facts. If the data cannot answer, say so. "
    "Write 3-6 short sentences in plain English."
)
ROUTER_SYSTEM = (
    'Choose which operation best matches the administrator question. Return JSON {"operation": "<id>"} where <id> is one of the listed ids, '
    'or "unsupported" if none fits.'
)

KEYWORDS = [
    ("most_negative_category", ("which category", "most negative", "worst category")),
    ("low_ratings", ("low rating", "low-rating", "lowest", "why are customers giving", "poor rating", "bad rating")),
    ("priorities", ("priority", "priorities", "urgent", "critical")),
    ("monthly_summary", ("this month", "monthly", "month")),
    ("common_complaints", ("complaint", "complain", "common issues", "problems")),
    ("improvements", ("improve", "prioritize", "prioritise", "recommend")),
    ("status_overview", ("status", "pending", "unresolved", "resolved", "backlog")),
]


def _base(days=None):
    qs = Feedback.objects.all()
    if days:
        qs = qs.filter(created_at__gte=timezone.now() - timedelta(days=days))
    return qs


def _subjects(qs, n=8):
    return [safety.prepare_text(s, 100) for s in qs.order_by("-created_at").values_list("subject", flat=True)[:n]]


def op_common_complaints():
    qs = _base(90).filter(Q(feedback_type=Feedback.Type.COMPLAINT) | Q(analysis__sentiment="negative")).distinct()
    by_cat = list(qs.values("category__name").annotate(n=Count("id", distinct=True)).order_by("-n")[:5])
    return qs, {"complaints_by_category": by_cat, "sample_subjects": _subjects(qs)}


def op_low_ratings():
    qs = _base(90).filter(rating__lte=2)
    by_cat = list(qs.values("category__name").annotate(n=Count("id")).order_by("-n")[:5])
    return qs, {"low_rated_by_category": by_cat, "average_rating_of_these": qs.aggregate(a=Avg("rating"))["a"], "sample_subjects": _subjects(qs)}


def op_most_negative_category():
    qs = _base(90)
    rows = list(qs.values("category__name").annotate(total=Count("id"), negative=Count("id", filter=Q(analysis__sentiment="negative")))
                .order_by("-negative", "-total")[:5])
    return qs, {"categories_ranked_by_negative_feedback": rows}


def op_priorities():
    qs = _base(90)
    rows = list(qs.exclude(suggested_priority="").values("suggested_priority").annotate(n=Count("id")).order_by("-n"))
    open_critical = qs.filter(suggested_priority="critical", status__in=["pending", "in_progress"]).count()
    return qs, {"priority_counts": rows, "open_critical_or_high": qs.filter(suggested_priority__in=["critical", "high"], status__in=["pending", "in_progress"]).count(),
                "open_critical": open_critical}


def op_monthly_summary():
    now = timezone.now()
    qs = Feedback.objects.filter(created_at__year=now.year, created_at__month=now.month)
    return qs, {
        "month": now.strftime("%B %Y"), "total": qs.count(), "average_rating": qs.aggregate(a=Avg("rating"))["a"],
        "sentiment": list(qs.values("analysis__sentiment").annotate(n=Count("id"))),
        "status": list(qs.values("status").annotate(n=Count("id"))),
        "top_categories": list(qs.values("category__name").annotate(n=Count("id")).order_by("-n")[:3]),
    }


def op_status_overview():
    qs = _base()
    return qs, {"by_status": list(qs.values("status").annotate(n=Count("id"))),
                "open_complaints": qs.filter(feedback_type=Feedback.Type.COMPLAINT, status__in=["pending", "in_progress"]).count()}


def op_improvements():
    qs = _base(90).filter(rating__lte=3)
    return qs, {"low_or_mid_rated_by_category": list(qs.values("category__name").annotate(n=Count("id")).order_by("-n")[:5]),
                "sample_subjects": _subjects(qs, 10)}


OPERATIONS = {
    "common_complaints": ("Most common complaints (last 90 days)", op_common_complaints),
    "low_ratings": ("Why customers give low ratings (last 90 days)", op_low_ratings),
    "most_negative_category": ("Which category has the most negative feedback", op_most_negative_category),
    "priorities": ("Priority overview", op_priorities),
    "monthly_summary": ("This month's feedback summary", op_monthly_summary),
    "status_overview": ("Status and unresolved complaints", op_status_overview),
    "improvements": ("What to improve first", op_improvements),
}


def route_question(question, user):
    """Map a question to an operation id. Keywords first (free, deterministic); AI only for the leftovers."""
    q = question.lower()
    for op, words in KEYWORDS:
        if any(w in q for w in words):
            return op
    try:
        data = run_json(user, "assistant_router", ROUTER_SYSTEM,
                        "Operations: " + ", ".join(OPERATIONS) + f"\n<data>{safety.prepare_text(question, 300)}</data>")
        op = clean_str(data.get("operation"), 40)
        return op if op in OPERATIONS else None  # anything the model invents is rejected
    except (gemini_client.AIError, safety.AIThrottled):
        return None


def _jsonable(data):
    return json.loads(json.dumps(data, default=lambda o: round(float(o), 2)))


def fallback_text(label, data):
    lines = [label + ":"]
    for k, v in data.items():
        lines.append(f"- {k.replace('_', ' ')}: {v}")
    return "\n".join(lines) + "\n(Raw numbers shown because AI is unavailable.)"


def answer(question, user):
    """Return a dict: answer, operation, record_count, date_from, date_to, used_ai, data, notice."""
    question = safety.prepare_text(question, 300)
    op = route_question(question, user)
    if op is None:
        return {"answer": "I can only answer questions about stored feedback, such as: " + "; ".join(l for l, _ in OPERATIONS.values()) + ".",
                "operation": None, "record_count": 0, "date_from": None, "date_to": None, "used_ai": False, "data": {}, "notice": ""}
    label, fn = OPERATIONS[op]
    qs, data = fn()
    data = _jsonable(data)
    dates = qs.order_by("created_at").values_list("created_at", flat=True)
    count = qs.count()
    first, last = (dates.first(), dates.last()) if count else (None, None)
    result = {"operation": op, "label": label, "record_count": count, "date_from": first.date() if first else None,
              "date_to": last.date() if last else None, "data": data, "notice": ""}
    try:
        text = run_text(user, "assistant", EXPLAIN_SYSTEM,
                        f"Question: {safety.prepare_text(question, 300)}\n<data>\n{json.dumps(data)}\n</data>")
        result.update(answer=text[:1500], used_ai=True)
    except gemini_client.AINotConfigured:
        result.update(answer=fallback_text(label, data), used_ai=False, notice="AI is not configured. Showing the computed numbers.")
    except (gemini_client.AIError, safety.AIThrottled) as exc:
        result.update(answer=fallback_text(label, data), used_ai=False, notice=f"AI unavailable ({clean_str(exc, 100)}). Showing the computed numbers.")
    return result
