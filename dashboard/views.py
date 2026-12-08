"""User dashboard, admin dashboard and the admin feedback-management views."""
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Avg, Count, Q
from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.permissions import admin_required
from core.models import log_activity
from feedback.forms import AdminFeedbackEditForm, PriorityForm, ReplyForm, StatusForm
from feedback.models import Category, Feedback, FeedbackReply
from notifications.services import notify

from .filters import filter_feedback

User = get_user_model()


@login_required
def home(request):
    """Send each role to its own dashboard."""
    return redirect("dashboard:admin" if request.user.is_platform_admin else "dashboard:user")


@login_required
def user_dashboard(request):
    mine = Feedback.objects.filter(user=request.user)
    stats = mine.aggregate(
        total=Count("id"), avg=Avg("rating"),
        pending=Count("id", filter=Q(status=Feedback.Status.PENDING)),
        in_progress=Count("id", filter=Q(status=Feedback.Status.IN_PROGRESS)),
        resolved=Count("id", filter=Q(status=Feedback.Status.RESOLVED)),
    )
    recent = mine.select_related("category", "analysis").order_by("-created_at")[:5]
    return render(request, "dashboard/user.html", {"stats": stats, "recent": recent})


def _fill_days(rows, days):
    """Turn [{day, n}] into a list with a zero for every day, so the chart has no gaps."""
    by_day = {r["day"]: r["n"] for r in rows}
    start = timezone.localdate() - timedelta(days=days - 1)
    labels = [start + timedelta(days=i) for i in range(days)]
    return [d.strftime("%d %b") for d in labels], [by_day.get(d, 0) for d in labels]


def build_dashboard_data():
    """All admin dashboard numbers come from ORM aggregations on real data. Nothing is hard-coded."""
    s = Feedback.objects.aggregate(
        total=Count("id"), avg=Avg("rating"),
        positive=Count("id", filter=Q(analysis__sentiment="positive")),
        negative=Count("id", filter=Q(analysis__sentiment="negative")),
        neutral=Count("id", filter=Q(analysis__sentiment="neutral")),
        pending_complaints=Count("id", filter=Q(feedback_type=Feedback.Type.COMPLAINT, status__in=["pending", "in_progress"])),
        resolved_complaints=Count("id", filter=Q(feedback_type=Feedback.Type.COMPLAINT, status="resolved")),
    )
    s["users"] = User.objects.filter(role=User.Role.USER).count()
    since = timezone.localdate() - timedelta(days=29)
    daily = (Feedback.objects.filter(created_at__date__gte=since).annotate(day=TruncDate("created_at"))
             .values("day").annotate(n=Count("id")))
    labels, counts = _fill_days(list(daily), 30)
    cats = list(Feedback.objects.values("category__name").annotate(n=Count("id")).order_by("-n"))
    ratings = {r["rating"]: r["n"] for r in Feedback.objects.values("rating").annotate(n=Count("id"))}
    status = {r["status"]: r["n"] for r in Feedback.objects.values("status").annotate(n=Count("id"))}
    charts = {
        "over_time": {"labels": labels, "data": counts},
        "sentiment": {"labels": ["Positive", "Negative", "Neutral"], "data": [s["positive"], s["negative"], s["neutral"]]},
        "category": {"labels": [c["category__name"] for c in cats], "data": [c["n"] for c in cats]},
        "rating": {"labels": ["1", "2", "3", "4", "5"], "data": [ratings.get(i, 0) for i in range(1, 6)]},
        "status": {"labels": [l for _, l in Feedback.Status.choices], "data": [status.get(v, 0) for v, _ in Feedback.Status.choices]},
    }
    return s, charts


@admin_required
def admin_dashboard(request):
    stats, charts = build_dashboard_data()
    recent = Feedback.objects.select_related("user", "category", "analysis").order_by("-created_at")[:8]
    return render(request, "dashboard/admin.html", {"stats": stats, "charts": charts, "recent": recent})


@admin_required
def manage_list(request):
    qs = filter_feedback(request.GET)
    page = Paginator(qs, 12).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "dashboard/manage_list.html", {
        "page": page, "qs_string": params.urlencode(), "f": request.GET,
        "categories": Category.objects.all(), "statuses": Feedback.Status.choices, "types": Feedback.Type.choices,
        "priorities": Feedback.Priority.choices, "total": qs.count(),
    })


def detail_context(fb, reply_form=None, draft_notice="", ai_draft=False):
    """Everything the admin detail page needs (also used by the AI draft view)."""
    return {
        "fb": fb, "replies": fb.replies.select_related("admin"), "analysis": getattr(fb, "analysis", None),
        "reply_form": reply_form or ReplyForm(), "statuses": Feedback.Status.choices, "priorities": Feedback.Priority.choices,
        "draft_notice": draft_notice, "ai_draft": ai_draft,
    }


def _get_fb(tracking_id):
    return get_object_or_404(Feedback.objects.select_related("user", "category"), tracking_id=tracking_id.upper())


@admin_required
def manage_detail(request, tracking_id):
    return render(request, "dashboard/manage_detail.html", detail_context(_get_fb(tracking_id)))


def _apply_status(request, fb, new_status):
    """Change status (admins only) and notify the owner. Returns True if it changed."""
    if new_status == fb.status or new_status not in Feedback.Status.values:
        return False
    fb.status = new_status
    fb.save(update_fields=["status", "updated_at"])
    label = fb.get_status_display()
    if new_status == Feedback.Status.RESOLVED:
        notify(fb.user, "resolved", f"Your feedback {fb.tracking_id} has been resolved.", fb.get_absolute_url())
    else:
        notify(fb.user, "status", f"Status of {fb.tracking_id} changed to {label}.", fb.get_absolute_url())
    log_activity(request.user, "status_change", f"{fb.tracking_id} -> {new_status}")
    return True


@admin_required
@require_POST
def manage_reply(request, tracking_id):
    """Save a reply. This is the ONLY place a reply is created, and it needs an explicit admin POST (AI drafts are never auto-sent)."""
    fb = _get_fb(tracking_id)
    form = ReplyForm(request.POST)
    if not form.is_valid():
        messages.error(request, "The reply could not be sent. " + " ".join(sum(form.errors.values(), [])))
        return render(request, "dashboard/manage_detail.html", detail_context(fb, form))
    reply = form.save(commit=False)
    reply.feedback, reply.admin = fb, request.user
    reply.ai_assisted = request.POST.get("ai_assisted") == "1"
    reply.save()
    notify(fb.user, "reply", f"New reply on {fb.tracking_id}.", fb.get_absolute_url())
    log_activity(request.user, "reply", fb.tracking_id)
    new_status = request.POST.get("status")
    if new_status:
        _apply_status(request, fb, new_status)
    elif fb.status == Feedback.Status.PENDING:
        _apply_status(request, fb, Feedback.Status.IN_PROGRESS)
    messages.success(request, "Reply sent to the user.")
    return redirect("dashboard:manage_detail", tracking_id=fb.tracking_id)


@admin_required
def manage_reply_edit(request, tracking_id, pk):
    fb = _get_fb(tracking_id)
    reply = get_object_or_404(FeedbackReply, pk=pk, feedback=fb)
    form = ReplyForm(request.POST or None, instance=reply)
    if request.method == "POST" and form.is_valid():
        form.save()
        log_activity(request.user, "reply_edit", fb.tracking_id)
        messages.success(request, "Reply updated.")
        return redirect("dashboard:manage_detail", tracking_id=fb.tracking_id)
    return render(request, "dashboard/reply_edit.html", {"fb": fb, "form": form, "reply": reply})


@admin_required
@require_POST
def manage_status(request, tracking_id):
    fb = _get_fb(tracking_id)
    form = StatusForm(request.POST)
    if form.is_valid() and _apply_status(request, fb, form.cleaned_data["status"]):
        messages.success(request, f"Status changed to {fb.get_status_display()}.")
    else:
        messages.info(request, "Status not changed.")
    return redirect("dashboard:manage_detail", tracking_id=fb.tracking_id)


@admin_required
@require_POST
def manage_priority(request, tracking_id):
    """Admin override of the AI-suggested priority."""
    fb = _get_fb(tracking_id)
    form = PriorityForm(request.POST)
    if form.is_valid():
        fb.suggested_priority, fb.priority_overridden = form.cleaned_data["priority"], True
        fb.save(update_fields=["suggested_priority", "priority_overridden", "updated_at"])
        log_activity(request.user, "priority_override", f"{fb.tracking_id} -> {fb.suggested_priority}")
        messages.success(request, "Priority updated (admin override).")
    return redirect("dashboard:manage_detail", tracking_id=fb.tracking_id)


@admin_required
@require_POST
def manage_review(request, tracking_id):
    """Admin marks the AI analysis as reviewed."""
    fb = _get_fb(tracking_id)
    analysis = getattr(fb, "analysis", None)
    if analysis:
        analysis.reviewed_by, analysis.reviewed_at = request.user, timezone.now()
        analysis.save(update_fields=["reviewed_by", "reviewed_at"])
        messages.success(request, "Analysis marked as reviewed.")
    return redirect("dashboard:manage_detail", tracking_id=fb.tracking_id)


@admin_required
def manage_edit(request, tracking_id):
    fb = _get_fb(tracking_id)
    form = AdminFeedbackEditForm(request.POST or None, instance=fb)
    if request.method == "POST" and form.is_valid():
        form.save()
        log_activity(request.user, "admin_edit", fb.tracking_id)
        messages.success(request, "Feedback updated.")
        return redirect("dashboard:manage_detail", tracking_id=fb.tracking_id)
    return render(request, "dashboard/manage_edit.html", {"fb": fb, "form": form})


@admin_required
def manage_delete(request, tracking_id):
    fb = _get_fb(tracking_id)
    if request.method == "POST":
        log_activity(request.user, "admin_delete", fb.tracking_id)
        fb.delete()
        messages.success(request, "Feedback deleted.")
        return redirect("dashboard:manage_list")
    return render(request, "dashboard/manage_delete.html", {"fb": fb})
