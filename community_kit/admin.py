from django.contrib import admin

from .models import (
    CommunityComment,
    CommunityPost,
    CommunityProfile,
    CommunitySettings,
    CommunitySubscription,
)


@admin.register(CommunitySettings)
class CommunitySettingsAdmin(admin.ModelAdmin):
    list_display = ("community_title", "post_label_plural", "allow_public_read", "updated_at")


@admin.register(CommunityProfile)
class CommunityProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "display_name", "dsgvo_consent", "created_at")
    search_fields = ("user__username", "display_name")


@admin.register(CommunityPost)
class CommunityPostAdmin(admin.ModelAdmin):
    list_display = ("title", "author", "is_published", "created_at")
    list_filter = ("is_published",)
    search_fields = ("title", "body", "details", "tags")


@admin.register(CommunityComment)
class CommunityCommentAdmin(admin.ModelAdmin):
    list_display = ("post", "author", "rating", "reaction_emoji", "created_at")


@admin.register(CommunitySubscription)
class CommunitySubscriptionAdmin(admin.ModelAdmin):
    list_display = ("follower", "author", "created_at")
