from django.conf import settings
from django.db import models


class AIRequestLog(models.Model):
    """One row per AI call. Used for per-user hourly throttling and for transparency."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="ai_requests")
    feature = models.CharField(max_length=30)
    used_ai = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class AIReport(models.Model):
    """Saved result of an admin AI tool (summary, assistant answer, improvement suggestions)."""

    class Kind(models.TextChoices):
        SUMMARY = "summary", "Feedback summary"
        ASSISTANT = "assistant", "Assistant answer"
        IMPROVEMENTS = "improvements", "Improvement suggestions"

    kind = models.CharField(max_length=20, choices=Kind.choices)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="ai_reports")
    question = models.CharField(max_length=300, blank=True)
    content = models.JSONField(default=dict)
    record_count = models.PositiveIntegerField(default=0)
    date_from = models.DateField(null=True, blank=True)
    date_to = models.DateField(null=True, blank=True)
    used_ai = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.kind} ({self.record_count} records)"
