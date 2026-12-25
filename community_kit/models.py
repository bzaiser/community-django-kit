import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class CommunitySettings(models.Model):
    community_title = models.CharField(max_length=120, default="Community")
    subtitle = models.CharField(
        max_length=260,
        blank=True,
        default="Teile deine persönlichen Rezepte, entdecke neue Routinen und sammle XP & Streaks.",
    )
    post_label = models.CharField(max_length=60, default="Beitrag")
    post_label_plural = models.CharField(max_length=60, default="Beiträge")
    details_field_label = models.CharField(max_length=80, default="Rezept / Details")
    allow_public_read = models.BooleanField(default=True)
    require_dsgvo_consent = models.BooleanField(default=True)
    require_access_unlock = models.BooleanField(
        default=False,
        help_text="Wenn aktiv, können nur freigeschaltete Mitglieder (z. B. via DIY-Stick) oder Staff neue Beiträge erstellen.",
    )
    show_promo_card = models.BooleanField(default=False)
    promo_badge = models.CharField(max_length=32, blank=True, default="NEU")
    promo_title = models.CharField(max_length=120, blank=True, default="")
    promo_text = models.TextField(blank=True, default="")
    promo_cta_label = models.CharField(max_length=60, blank=True, default="Jetzt im Shop ansehen")
    promo_url = models.CharField(max_length=200, blank=True, default="/shop/")
    rules_title = models.CharField(max_length=120, blank=True, default="Netiquette (Umgangsregeln)")
    rules_text = models.TextField(
        blank=True,
        default="Seid respektvoll und freundlich zueinander. Beleidigungen, Hassrede, Diskriminierung und Spam werden nicht toleriert. Veröffentliche nur eigene Rezepte/Routinen und respektiere das Urheberrecht anderer.",
    )
    disclaimer_title = models.CharField(max_length=120, blank=True, default="Haftungsausschluss für Nutzerinhalte")
    disclaimer_text = models.TextField(
        blank=True,
        default="Die Community dient dem Austausch unter Nutzern. Geteilte Rezepte und Routinen spiegeln ausschließlich deren eigene Erfahrungen wider. Es wird keine Haftung für Richtigkeit, Sicherheit oder Verträglichkeit übernommen.",
    )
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
    is_creator_unlocked = models.BooleanField(default=False, db_index=True)
    unlock_source_ref = models.CharField(max_length=120, blank=True, default="")
    unlocked_at = models.DateTimeField(null=True, blank=True)
    xp = models.PositiveIntegerField(default=0, db_index=True)
    streak_days = models.PositiveIntegerField(default=0)
    last_activity_date = models.DateField(null=True, blank=True)
    badges_json = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def label(self) -> str:
        return self.display_name or self.user.get_full_name() or self.user.get_username()

    @property
    def initials(self) -> str:
        parts = [p for p in self.label.replace("_", " ").split() if p]
        if len(parts) >= 2:
            return (parts[0][0] + parts[1][0]).upper()
        return (self.label[:2] or "MS").upper()

    @property
    def level(self) -> int:
        return 1 + (self.xp // 100)

    @property
    def level_title(self) -> str:
        titles = [
            "Neuling",
            "Duft-Entdecker",
            "Aura-Kenner",
            "Aroma-Alchemist",
            "Atem-Meister",
            "Community-Legende",
        ]
        return titles[min(self.level - 1, len(titles) - 1)]

    @property
    def xp_in_level(self) -> int:
        return self.xp % 100

    @property
    def xp_next_level(self) -> int:
        return self.level * 100

    @property
    def xp_remaining(self) -> int:
        return 100 - self.xp_in_level

    @property
    def xp_percent(self) -> int:
        return min(100, self.xp_in_level)

    @property
    def earned_badges(self) -> list[dict]:
        from .gamification import get_badge_specs
        keys = set(self.badges_json or [])
        return [b for b in get_badge_specs() if b["key"] in keys]

    def __str__(self):
        return f"Community-Profil: {self.label}"


class CommunityPost(models.Model):
    CATEGORY_CHOICES = [
        ("recipe", "Duft-Rezept"),
        ("aura", "Atem-Aura"),
        ("ritual", "Ritual & Routine"),
        ("tip", "Tipp & Wissen"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="community_posts",
    )
    category = models.CharField(max_length=32, choices=CATEGORY_CHOICES, default="recipe", db_index=True)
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

    @property
    def audio_label(self) -> str:
        if not self.audio_file:
            return ""
        name = (self.audio_file.name or "").rsplit("/", 1)[-1]
        if "." in name:
            name = name.rsplit(".", 1)[0]
        return name.replace("-", " ").replace("_", " ").strip()

    @property
    def category_icon(self) -> str:
        return {
            "recipe": "bi-droplet-half",
            "aura": "bi-stars",
            "ritual": "bi-wind",
            "tip": "bi-lightbulb",
        }.get(self.category, "bi-stars")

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


class CommunityReaction(models.Model):
    KIND_CHOICES = [
        ("like", "Gefällt mir"),
        ("tried", "Ausprobiert / Nachgemacht"),
    ]
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="community_reactions",
    )
    post = models.ForeignKey(
        CommunityPost,
        on_delete=models.CASCADE,
        related_name="reactions",
    )
    kind = models.CharField(max_length=16, choices=KIND_CHOICES, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "post", "kind")

    def __str__(self):
        return f"{self.user} · {self.kind} · {self.post.title}"


class CommunityChallenge(models.Model):
    ACTION_CHOICES = [
        ("tried", "Rezepte/Auren ausprobieren"),
        ("post", "Beiträge teilen"),
        ("comment", "Kommentare schreiben"),
        ("any", "Beliebige Community-Aktion"),
    ]
    title = models.CharField(max_length=140)
    description = models.TextField(blank=True, default="")
    action_kind = models.CharField(max_length=16, choices=ACTION_CHOICES, default="tried")
    target_count = models.PositiveSmallIntegerField(default=3)
    reward_xp = models.PositiveSmallIntegerField(default=75)
    starts_at = models.DateField(null=True, blank=True)
    ends_at = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_active", "-created_at"]

    def __str__(self):
        return f"{self.title} (+{self.reward_xp} XP)"
