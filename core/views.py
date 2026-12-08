from django.contrib import messages
from django.shortcuts import redirect, render

from feedback.models import Feedback

from .forms import ContactForm


def home(request):
    """Landing page. The numbers shown are real counts from the database."""
    stats = {"total": Feedback.objects.count(), "resolved": Feedback.objects.filter(status=Feedback.Status.RESOLVED).count()}
    return render(request, "core/home.html", {"stats": stats})


def about(request):
    return render(request, "core/about.html")


def contact(request):
    form = ContactForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Thanks! Your message has been received.")
        return redirect("core:contact")
    return render(request, "core/contact.html", {"form": form})


def error_403(request, exception=None):
    return render(request, "errors/403.html", status=403)


def error_404(request, exception=None):
    return render(request, "errors/404.html", status=404)


def error_500(request):
    return render(request, "errors/500.html", status=500)
