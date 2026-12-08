"""Admin-only AI tool views. Each one is @admin_required and POST-only when it triggers an AI call."""
from datetime import timedelta

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.permissions import admin_required
from core.models import log_activity
from dashboard.views import detail_context
from feedback.forms import ReplyForm
from feedback.models import Feedback
from notifications.services import notify_admins

from . import services
from .forms import QuestionForm, RangeForm
from .models import AIReport
from .services import feedback_assistant, improvements, response_generator, summarizer


def _range_qs(form):
    qs = Feedback.objects.all()
    qs = qs.filter(created_at__gte=timezone.now() - timedelta(days=form.cleaned_data["days"]))
    if form.cleaned_data.get("category"):
        qs = qs.filter(category=form.cleaned_data["category"])
    return qs


@admin_required
def analytics(request):
    sentiment = {r["analysis__sentiment"]: r["n"] for r in Feedback.objects.values("analysis__sentiment").annotate(n=Count("id"))}
    ai_count = Feedback.objects.filter(analysis__source="ai").count()
    return render(request, "ai/analytics.html", {
        "range_form": RangeForm(), "question_form": QuestionForm(), "sentiment": sentiment, "ai_count": ai_count,
        "total": Feedback.objects.count(), "reports": AIReport.objects.select_related("created_by")[:6],
        "examples": [l for l, _ in feedback_assistant.OPERATIONS.values()],
    })


@admin_required
@require_POST
def analyze(request, tracking_id):
    """Re-run sentiment + priority analysis for one feedback."""
    fb = get_object_or_404(Feedback.objects.select_related("user", "category"), tracking_id=tracking_id.upper())
    services.analyze_feedback(fb)
    messages.success(request, "Analysis refreshed.")
    return redirect("dashboard:manage_detail", tracking_id=fb.tracking_id)


@admin_required
@require_POST
def generate_response(request, tracking_id):
    """Create a DRAFT reply for the admin to review. Nothing is saved or sent here."""
    fb = get_object_or_404(Feedback.objects.select_related("user", "category"), tracking_id=tracking_id.upper())
    draft, used_ai, notice = response_generator.generate_reply_draft(fb, request.user)
    ctx = detail_context(fb, ReplyForm(initial={"message": draft}), notice, ai_draft=used_ai)
    ctx["draft_ready"] = True
    return render(request, "dashboard/manage_detail.html", ctx)


@admin_required
@require_POST
def summarize(request):
    """Summarise selected feedback (checkbox ids from the list) or a date range chosen on the analytics page."""
    ids = [i for i in request.POST.getlist("ids") if i.isdigit()]
    if ids:
        qs = Feedback.objects.filter(pk__in=ids)
    else:
        form = RangeForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Choose a valid range.")
            return redirect("ai:analytics")
        qs = _range_qs(form)
    result, meta, used_ai, notice = summarizer.summarize(qs, request.user)
    if result is None:
        messages.warning(request, notice)
        return redirect("ai:analytics")
    report = AIReport.objects.create(kind="summary", created_by=request.user, content=result, record_count=meta["record_count"],
                                     date_from=meta["date_from"], date_to=meta["date_to"], used_ai=used_ai)
    log_activity(request.user, "ai_summary", f"{meta['record_count']} records")
    return render(request, "ai/summary.html", {"result": result, "meta": meta, "used_ai": used_ai, "notice": notice, "report": report})


@admin_required
@require_POST
def suggest_improvements(request):
    form = RangeForm(request.POST)
    if not form.is_valid():
        return redirect("ai:analytics")
    items, meta, used_ai, notice = improvements.suggest(_range_qs(form), request.user)
    AIReport.objects.create(kind="improvements", created_by=request.user, content={"suggestions": items}, record_count=meta["record_count"],
                            date_from=meta["date_from"], date_to=meta["date_to"], used_ai=used_ai)
    return render(request, "ai/improvements.html", {"items": items, "meta": meta, "used_ai": used_ai, "notice": notice})


@admin_required
def assistant(request):
    form = QuestionForm(request.POST or None)
    result = None
    if request.method == "POST" and form.is_valid():
        result = feedback_assistant.answer(form.cleaned_data["question"], request.user)
        AIReport.objects.create(kind="assistant", created_by=request.user, question=form.cleaned_data["question"][:300],
                                content={"answer": result["answer"], "operation": result["operation"]},
                                record_count=result["record_count"], date_from=result["date_from"], date_to=result["date_to"],
                                used_ai=result["used_ai"])
    return render(request, "ai/assistant.html", {"form": form, "result": result,
                                                 "examples": [l for l, _ in feedback_assistant.OPERATIONS.values()]})
