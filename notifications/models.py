from django.conf import settings
from django.db import models


class Notification(models.Model):
    class Kind(models.TextChoices):
        SUBMITTED = "submitted", "Feedback submitted"
        STATUS = "status", "Status changed"
        REPLY = "reply", "Admin reply"
        RESOLVED = "resolved", "Resolved"
        NEW_FEEDBACK = "new_feedback", "New feedback"
        CRITICAL = "critical", "Critical priority"
        COMPLAINT = "complaint", "Unresolved complaint"
        SYSTEM = "system", "System"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    message = models.CharField(max_length=255)
    notification_type = models.CharField(max_length=20, choices=Kind.choices, default=Kind.SYSTEM)
    link = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user_id}: {self.message[:40]}"
