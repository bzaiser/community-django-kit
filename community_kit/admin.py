from django.contrib import admin

from .models import (
    CommunityChallenge,
    CommunityComment,
    CommunityPost,
    CommunityProfile,
    CommunityReaction,
    CommunitySettings,
    CommunitySubscription,
)


@admin.register(CommunitySettings)
class CommunitySettingsAdmin(admin.ModelAdmin):
    list_display = ("community_title", "post_label_plural", "allow_public_read", "updated_at")


@admin.register(CommunityProfile)
class CommunityProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "display_name", "xp", "streak_days", "dsgvo_consent", "created_at")
    search_fields = ("user__username", "display_name")


@admin.register(CommunityPost)
class CommunityPostAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "author", "is_published", "created_at")
    list_filter = ("is_published", "category")
    search_fields = ("title", "body", "details", "tags")


@admin.register(CommunityComment)
class CommunityCommentAdmin(admin.ModelAdmin):
    list_display = ("post", "author", "rating", "reaction_emoji", "created_at")


@admin.register(CommunitySubscription)
class CommunitySubscriptionAdmin(admin.ModelAdmin):
    list_display = ("follower", "author", "created_at")


@admin.register(CommunityReaction)
class CommunityReactionAdmin(admin.ModelAdmin):
    list_display = ("user", "post", "kind", "created_at")
    list_filter = ("kind",)


@admin.register(CommunityChallenge)
class CommunityChallengeAdmin(admin.ModelAdmin):
    list_display = ("title", "action_kind", "target_count", "reward_xp", "is_active")
    list_filter = ("is_active", "action_kind")
