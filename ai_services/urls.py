from django.urls import path

from . import views

app_name = "ai"
urlpatterns = [
    path("", views.analytics, name="analytics"),
    path("assistant/", views.assistant, name="assistant"),
    path("summarize/", views.summarize, name="summarize"),
    path("improvements/", views.suggest_improvements, name="improvements"),
    path("analyze/<str:tracking_id>/", views.analyze, name="analyze"),
    path("response/<str:tracking_id>/", views.generate_response, name="response"),
]
