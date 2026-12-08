"""One place to create notifications, so views never build Notification rows by hand."""
from django.contrib.auth import get_user_model

from .models import Notification


def notify(user, kind, message, link=""):
    return Notification.objects.create(user=user, notification_type=kind, message=message[:255], link=link)


def notify_admins(kind, message, link=""):
    """Send one notification to every active administrator."""
    User = get_user_model()
    admins = User.objects.filter(is_active=True).filter(role="admin") | User.objects.filter(is_active=True, is_superuser=True)
    Notification.objects.bulk_create([
        Notification(user=u, notification_type=kind, message=message[:255], link=link) for u in admins.distinct()
    ])
