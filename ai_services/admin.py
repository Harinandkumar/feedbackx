from django.contrib import admin

from .models import AIReport, AIRequestLog

admin.site.register(AIRequestLog)
admin.site.register(AIReport)
