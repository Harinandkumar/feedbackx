from django.contrib import admin

from .models import Category, Feedback, FeedbackAnalysis, FeedbackReply


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "is_active")


class ReplyInline(admin.TabularInline):
    model = FeedbackReply
    extra = 0


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ("tracking_id", "subject", "user", "category", "rating", "status", "created_at")
    list_filter = ("status", "category", "feedback_type", "rating")
    search_fields = ("tracking_id", "subject", "user__email", "user__full_name")
    inlines = [ReplyInline]


@admin.register(FeedbackAnalysis)
class AnalysisAdmin(admin.ModelAdmin):
    list_display = ("feedback", "sentiment", "confidence", "priority", "source")
