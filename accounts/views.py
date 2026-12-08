from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from core.models import log_activity
from notifications.services import notify

from .forms import LoginForm, ProfileForm, RegisterForm


def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard:home")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user, backend="accounts.backends.EmailBackend")
        notify(user, "system", "Welcome to FeedBackX. You can now submit feedback and track every reply.", "")
        log_activity(user, "register", user.email)
        messages.success(request, "Account created. Welcome to FeedBackX!")
        return redirect("dashboard:home")
    return render(request, "accounts/register.html", {"form": form})


def login_view(request):
    """Login with brute-force protection: 5 failures lock that email+IP for 15 minutes."""
    if request.user.is_authenticated:
        return redirect("dashboard:home")
    form = LoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"]
        key = f"login-fail:{email.lower()}:{request.META.get('REMOTE_ADDR', '')}"
        if cache.get(key, 0) >= settings.LOGIN_MAX_FAILURES:
            messages.error(request, "Too many failed attempts. Try again in 15 minutes.")
        else:
            user = authenticate(request, username=email, password=form.cleaned_data["password"])
            if user is None:
                cache.set(key, cache.get(key, 0) + 1, settings.LOGIN_LOCKOUT_SECONDS)
                messages.error(request, "Invalid email or password, or the account is deactivated.")
            else:
                cache.delete(key)
                login(request, user)
                nxt = request.POST.get("next") or request.GET.get("next")
                if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
                    return redirect(nxt)
                return redirect("dashboard:home")
    return render(request, "accounts/login.html", {"form": form, "next": request.GET.get("next", "")})


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect("core:home")


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Profile updated.")
        return redirect("accounts:profile")
    return render(request, "accounts/profile.html", {"form": form})
