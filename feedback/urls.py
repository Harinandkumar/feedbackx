from django.urls import path

from . import views

app_name = "feedback"
urlpatterns = [
    path("submit/", views.submit, name="submit"),
    path("mine/", views.my_feedback, name="mine"),
    path("<str:tracking_id>/", views.detail, name="detail"),
    path("<str:tracking_id>/edit/", views.edit, name="edit"),
    path("<str:tracking_id>/delete/", views.delete, name="delete"),
    path("<str:tracking_id>/attachment/", views.attachment, name="attachment"),
]
