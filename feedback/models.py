"""Feedback domain models: Category, Feedback, FeedbackReply, FeedbackAnalysis."""
import secrets

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse

from core.validators import validate_attachment

from .storage import PrivateStorage, attachment_path

# No look-alike characters (0/O, 1/I) so tracking IDs are easy to read out loud.
TRACKING_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class Category(models.Model):
    name = models.CharField(max_length=60, unique=True)
    description = models.CharField(max_length=200, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


def new_tracking_id():
    return "FBX-" + "".join(secrets.choice(TRACKING_ALPHABET) for _ in range(8))


class Feedback(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        IN_PROGRESS = "in_progress", "In Progress"
        RESOLVED = "resolved", "Resolved"
        REJECTED = "rejected", "Rejected"

    class Type(models.TextChoices):
        APPRECIATION = "appreciation", "Appreciation"
        COMPLAINT = "complaint", "Complaint"
        SUGGESTION = "suggestion", "Suggestion"
        GENERAL = "general", "General Feedback"

    class Priority(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    tracking_id = models.CharField(max_length=16, unique=True, editable=False, db_index=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="feedbacks")
    subject = models.CharField(max_length=150)
    description = models.TextField(max_length=3000)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="feedbacks")
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    feedback_type = models.CharField(max_length=20, choices=Type.choices, default=Type.GENERAL, db_index=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    suggested_priority = models.CharField(max_length=10, choices=Priority.choices, blank=True, db_index=True)
    priority_overridden = models.BooleanField(default=False, help_text="True when an administrator set the priority.")
    attachment = models.FileField(upload_to=attachment_path, storage=PrivateStorage(), blank=True, validators=[validate_attachment])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "created_at"]), models.Index(fields=["rating"])]

    def __str__(self):
        return f"{self.tracking_id}: {self.subject}"

    def save(self, *args, **kwargs):
        # Generate a unique tracking id on first save; retry on the (very unlikely) collision.
        if not self.tracking_id:
            tid = new_tracking_id()
            while Feedback.objects.filter(tracking_id=tid).exists():
                tid = new_tracking_id()
            self.tracking_id = tid
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("feedback:detail", args=[self.tracking_id])

    @property
    def is_open(self):
        return self.status in (self.Status.PENDING, self.Status.IN_PROGRESS)

    def user_can_modify(self):
        """Owners may edit/delete only while nobody has acted on the feedback yet."""
        return self.status == self.Status.PENDING and not self.replies.exists()


class FeedbackReply(models.Model):
    feedback = models.ForeignKey(Feedback, on_delete=models.CASCADE, related_name="replies")
    admin = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="replies_sent")
    message = models.TextField(max_length=3000)
    ai_assisted = models.BooleanField(default=False, help_text="The draft was suggested by AI and then reviewed and sent by an administrator.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"Reply to {self.feedback.tracking_id}"

    @property
    def was_edited(self):
        return (self.updated_at - self.created_at).total_seconds() > 2


class FeedbackAnalysis(models.Model):
    """Latest AI (or rule-based fallback) analysis of one feedback. Assistance only: never changes status."""

    class Sentiment(models.TextChoices):
        POSITIVE = "positive", "Positive"
        NEGATIVE = "negative", "Negative"
        NEUTRAL = "neutral", "Neutral"

    class Source(models.TextChoices):
        AI = "ai", "AI (Gemini)"
        RULES = "rules", "Rule-based fallback (no AI)"

    feedback = models.OneToOneField(Feedback, on_delete=models.CASCADE, related_name="analysis")
    sentiment = models.CharField(max_length=10, choices=Sentiment.choices, db_index=True)
    confidence = models.FloatField(default=0.0, validators=[MinValueValidator(0), MaxValueValidator(1)],
                                   help_text="Model-reported confidence. Not a calibrated probability.")
    reason = models.CharField(max_length=300, blank=True)
    priority = models.CharField(max_length=10, choices=Feedback.Priority.choices, blank=True)
    priority_explanation = models.CharField(max_length=400, blank=True)
    recommended_action = models.CharField(max_length=300, blank=True)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.RULES)
    model_name = models.CharField(max_length=80, blank=True)
    analyzed_at = models.DateTimeField(auto_now=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.feedback.tracking_id}: {self.sentiment}"
