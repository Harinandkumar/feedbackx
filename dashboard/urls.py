from django.urls import path

from . import views

app_name = "dashboard"
urlpatterns = [
    path("", views.home, name="home"),
    path("user/", views.user_dashboard, name="user"),
    path("admin/", views.admin_dashboard, name="admin"),
    path("manage/feedback/", views.manage_list, name="manage_list"),
    path("manage/feedback/<str:tracking_id>/", views.manage_detail, name="manage_detail"),
    path("manage/feedback/<str:tracking_id>/reply/", views.manage_reply, name="manage_reply"),
    path("manage/feedback/<str:tracking_id>/reply/<int:pk>/edit/", views.manage_reply_edit, name="manage_reply_edit"),
    path("manage/feedback/<str:tracking_id>/status/", views.manage_status, name="manage_status"),
    path("manage/feedback/<str:tracking_id>/priority/", views.manage_priority, name="manage_priority"),
    path("manage/feedback/<str:tracking_id>/review/", views.manage_review, name="manage_review"),
    path("manage/feedback/<str:tracking_id>/edit/", views.manage_edit, name="manage_edit"),
    path("manage/feedback/<str:tracking_id>/delete/", views.manage_delete, name="manage_delete"),
]
