from django.urls import path

from . import views

app_name = "community_kit"

urlpatterns = [
    path("", views.feed_view, name="feed"),
    path("post/new/", views.post_form_view, name="post_create"),
    path("post/<uuid:pk>/", views.post_detail_view, name="post_detail"),
    path("post/<uuid:pk>/edit/", views.post_form_view, name="post_edit"),
    path("post/<uuid:pk>/delete/", views.post_delete_view, name="post_delete"),
    path("post/<uuid:pk>/comment/", views.post_comment_view, name="post_comment"),
    path("post/<uuid:pk>/react/", views.post_react_view, name="post_react"),
    path("author/<int:author_id>/follow/", views.toggle_follow_view, name="toggle_follow"),
    path("profile/", views.profile_edit_view, name="profile_edit"),
    path("profile/<str:username>/", views.profile_detail_view, name="profile_detail"),
]
