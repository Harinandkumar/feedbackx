"""Core models: the audit trail (ActivityLog) and the Contact Us inbox."""
from django.conf import settings
from django.db import models


class ActivityLog(models.Model):
    """One row per important action (register, submit, reply, status change...)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="activity")
    action = models.CharField(max_length=50, db_index=True)
    description = models.CharField(max_length=255, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-timestamp"]

    def __str__(self):
        return f"{self.timestamp:%Y-%m-%d %H:%M} {self.action}"


def log_activity(user, action, description=""):
    """Small helper so views stay readable: log_activity(request.user, 'reply', 'FBX-123')."""
    return ActivityLog.objects.create(user=user if getattr(user, "is_authenticated", False) else None, action=action, description=description[:255])


class ContactMessage(models.Model):
    name = models.CharField(max_length=100)
    email = models.EmailField()
    message = models.TextField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name}: {self.message[:40]}"
