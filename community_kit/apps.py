from django.apps import AppConfig


class CommunityKitConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "community_kit"
    verbose_name = "Community, Kreationen & Profile Kit"

    def ready(self):
        try:
            from notify_kit.registry import register_notification_topic
        except Exception:
            return
        register_notification_topic(
            key="community.new_comment",
            label="Neuer Community-Kommentar",
            description="Informiert Autoren über neue Kommentare oder Bewertungen zu ihren Beiträgen.",
            icon="bi-chat-heart",
            default_enabled=True,
            staff_only=False,
        )
        register_notification_topic(
            key="community.new_post",
            label="Neuer Beitrag von abonniertem Autor",
            description="Informiert Follower über neue Beiträge abonnierter Autoren.",
            icon="bi-stars",
            default_enabled=True,
            staff_only=False,
        )
