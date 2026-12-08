from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST


@login_required
def notification_list(request):
    page = Paginator(request.user.notifications.all(), 15).get_page(request.GET.get("page"))
    return render(request, "notifications/list.html", {"page": page})


@login_required
@require_POST
def mark_read(request, pk):
    """Users can only touch their own notifications (get_object_or_404 on request.user.notifications)."""
    n = get_object_or_404(request.user.notifications, pk=pk)
    n.is_read = True
    n.save(update_fields=["is_read"])
    return redirect(n.link or "notifications:list")


@login_required
@require_POST
def mark_all_read(request):
    request.user.notifications.filter(is_read=False).update(is_read=True)
    return redirect("notifications:list")
