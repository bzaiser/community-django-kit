import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class CommunitySettings(models.Model):
    community_title = models.CharField(max_length=120, default="Community")
    post_label = models.CharField(max_length=60, default="Beitrag")
    post_label_plural = models.CharField(max_length=60, default="Beiträge")
    details_field_label = models.CharField(max_length=80, default="Rezept / Details")
    allow_public_read = models.BooleanField(default=True)
    require_dsgvo_consent = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return self.community_title


class CommunityProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="community_profile",
    )
    display_name = models.CharField(max_length=100, blank=True, default="")
    bio = models.TextField(blank=True, default="")
    avatar = models.FileField(upload_to="community_kit/avatars/%Y/%m/", blank=True, null=True)
    preset_avatar = models.CharField(max_length=16, blank=True, default="✨")
    dsgvo_consent = models.BooleanField(default=False)
    dsgvo_consented_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def label(self) -> str:
        return self.display_name or self.user.get_full_name() or self.user.get_username()

    def __str__(self):
        return f"Community-Profil: {self.label}"


class CommunityPost(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="community_posts",
    )
    title = models.CharField(max_length=200)
    details = models.TextField(blank=True, default="", help_text="z. B. Rezept, Materialien, Anleitung")
    body = models.TextField(blank=True, default="")
    tags = models.CharField(max_length=240, blank=True, default="", db_index=True)
    image = models.FileField(upload_to="community_kit/images/%Y/%m/", blank=True, null=True)
    audio_file = models.FileField(upload_to="community_kit/media/%Y/%m/", blank=True, null=True)
    accent_color = models.CharField(max_length=16, blank=True, default="")
    source_ref = models.CharField(max_length=120, blank=True, default="", db_index=True)
    custom_data_json = models.JSONField(default=dict, blank=True)
    is_published = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def tag_list(self) -> list[str]:
        return [t.strip() for t in self.tags.split(",") if t.strip()]

    @property
    def average_rating(self):
        vals = [c.rating for c in self.comments.all() if c.rating]
        return round(sum(vals) / len(vals), 1) if vals else None

    @property
    def rating_count(self) -> int:
        return sum(1 for c in self.comments.all() if c.rating)

    def __str__(self):
        return f"{self.title} ({self.author})"


class CommunityComment(models.Model):
    post = models.ForeignKey(CommunityPost, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="community_comments",
    )
    text = models.TextField()
    reaction_emoji = models.CharField(max_length=16, blank=True, default="")
    rating = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"Kommentar von {self.author} zu {self.post.title}"


class CommunitySubscription(models.Model):
    follower = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="community_following",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="community_followers",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("follower", "author")

    def __str__(self):
        return f"{self.follower} folgt {self.author}"
