from django.contrib import admin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("created_at", "user", "notification_type", "is_read")
    list_filter = ("notification_type", "is_read")
