"""User-facing feedback views. Every view checks the logged-in user owns the feedback (object-level permission)."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from ai_services.services import analyze_feedback
from core.models import log_activity
from notifications.services import notify, notify_admins

from .forms import FeedbackForm
from .models import Feedback


def _get_own_or_admin(request, tracking_id):
    """Owner or administrator may open a feedback; everyone else gets 403 (404 if it does not exist)."""
    fb = get_object_or_404(Feedback.objects.select_related("category", "user"), tracking_id=tracking_id.upper())
    if fb.user_id != request.user.id and not request.user.is_platform_admin:
        raise PermissionDenied
    return fb


def _admin_link(fb):
    return reverse("dashboard:manage_detail", args=[fb.tracking_id])


def _after_save_analysis(fb):
    """Run AI/fallback analysis; notify admins when it suggests Critical. Never blocks submission on failure."""
    analysis = analyze_feedback(fb)
    if analysis and analysis.priority == Feedback.Priority.CRITICAL:
        notify_admins("critical", f"Critical-priority feedback {fb.tracking_id}: {fb.subject[:80]}", _admin_link(fb))


@login_required
def submit(request):
    form = FeedbackForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        fb = form.save(commit=False)
        fb.user = request.user
        fb.save()
        notify(request.user, "submitted", f"Your feedback {fb.tracking_id} was submitted.", fb.get_absolute_url())
        notify_admins("new_feedback", f"New feedback {fb.tracking_id}: {fb.subject[:80]}", _admin_link(fb))
        if fb.feedback_type == Feedback.Type.COMPLAINT:
            notify_admins("complaint", f"New unresolved complaint {fb.tracking_id}", _admin_link(fb))
        log_activity(request.user, "feedback_submit", fb.tracking_id)
        _after_save_analysis(fb)
        messages.success(request, f"Thank you! Your feedback was submitted. Your tracking ID is {fb.tracking_id}.")
        return redirect(fb.get_absolute_url())
    return render(request, "feedback/submit.html", {"form": form})


@login_required
def my_feedback(request):
    qs = Feedback.objects.filter(user=request.user).select_related("category", "analysis")
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    if q:
        qs = qs.filter(Q(subject__icontains=q) | Q(tracking_id__icontains=q))
    if status in Feedback.Status.values:
        qs = qs.filter(status=status)
    page = Paginator(qs, 10).get_page(request.GET.get("page"))
    return render(request, "feedback/my_feedback.html", {"page": page, "q": q, "status": status, "statuses": Feedback.Status.choices})


@login_required
def detail(request, tracking_id):
    fb = _get_own_or_admin(request, tracking_id)
    if request.user.is_platform_admin and fb.user_id != request.user.id:
        return redirect("dashboard:manage_detail", tracking_id=fb.tracking_id)
    return render(request, "feedback/detail.html", {
        "fb": fb, "replies": fb.replies.select_related("admin"), "analysis": getattr(fb, "analysis", None), "can_modify": fb.user_can_modify(),
    })


@login_required
def edit(request, tracking_id):
    fb = get_object_or_404(Feedback, tracking_id=tracking_id.upper(), user=request.user)
    if not fb.user_can_modify():
        messages.error(request, "This feedback can no longer be edited because it is already being handled.")
        return redirect(fb.get_absolute_url())
    form = FeedbackForm(request.POST or None, request.FILES or None, instance=fb)
    if request.method == "POST" and form.is_valid():
        form.save()
        log_activity(request.user, "feedback_edit", fb.tracking_id)
        _after_save_analysis(fb)
        messages.success(request, "Feedback updated.")
        return redirect(fb.get_absolute_url())
    return render(request, "feedback/submit.html", {"form": form, "editing": fb})


@login_required
def delete(request, tracking_id):
    fb = get_object_or_404(Feedback, tracking_id=tracking_id.upper(), user=request.user)
    if not fb.user_can_modify():
        messages.error(request, "This feedback can no longer be deleted because it is already being handled.")
        return redirect(fb.get_absolute_url())
    if request.method == "POST":
        log_activity(request.user, "feedback_delete", fb.tracking_id)
        fb.delete()
        messages.success(request, "Feedback deleted.")
        return redirect("feedback:mine")
    return render(request, "feedback/confirm_delete.html", {"fb": fb})


@login_required
def attachment(request, tracking_id):
    """Serve the attachment only to its owner or an administrator."""
    fb = _get_own_or_admin(request, tracking_id)
    if not fb.attachment:
        raise Http404
    resp = FileResponse(fb.attachment.open("rb"), as_attachment=True)
    resp["X-Content-Type-Options"] = "nosniff"
    return resp
