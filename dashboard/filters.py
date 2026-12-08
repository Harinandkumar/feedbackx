"""Search / filter / sort logic for the admin feedback list, kept separate from the view so it is easy to test."""
from datetime import date

from django.db.models import Q

from feedback.models import Feedback


def _parse_date(value):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def filter_feedback(params, queryset=None):
    """Apply GET parameters to a Feedback queryset. Unknown or invalid values are simply ignored."""
    qs = queryset if queryset is not None else Feedback.objects.all()
    qs = qs.select_related("user", "category", "analysis")
    q = (params.get("q") or "").strip()
    if q:  # one box searches subject, tracking id, and the user's name or email
        qs = qs.filter(Q(subject__icontains=q) | Q(tracking_id__icontains=q) | Q(user__full_name__icontains=q) | Q(user__email__icontains=q))
    if params.get("category", "").isdigit():
        qs = qs.filter(category_id=int(params["category"]))
    if params.get("rating", "") in ("1", "2", "3", "4", "5"):
        qs = qs.filter(rating=int(params["rating"]))
    if params.get("type") in Feedback.Type.values:
        qs = qs.filter(feedback_type=params["type"])
    if params.get("status") in Feedback.Status.values:
        qs = qs.filter(status=params["status"])
    if params.get("priority") in Feedback.Priority.values:
        qs = qs.filter(suggested_priority=params["priority"])
    if params.get("sentiment") in ("positive", "negative", "neutral"):
        qs = qs.filter(analysis__sentiment=params["sentiment"])
    d_from, d_to = _parse_date(params.get("date_from")), _parse_date(params.get("date_to"))
    if d_from:
        qs = qs.filter(created_at__date__gte=d_from)
    if d_to:
        qs = qs.filter(created_at__date__lte=d_to)
    return qs.order_by("created_at" if params.get("sort") == "oldest" else "-created_at")
