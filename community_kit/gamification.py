from __future__ import annotations

from datetime import timedelta

from django.utils import timezone

from .models import (
    CommunityChallenge,
    CommunityComment,
    CommunityPost,
    CommunityProfile,
    CommunityReaction,
)

BADGE_SPECS = [
    {"key": "first_drop", "icon": "💧", "label": "Erster Tropfen", "hint": "Ersten Beitrag oder erste Mischung geteilt"},
    {"key": "breath_master", "icon": "🌬️", "label": "Atem-Meister", "hint": "3 Tage Streak oder 100+ XP erreicht"},
    {"key": "trendsetter", "icon": "🌟", "label": "Trendsetter", "hint": "Beiträge wurden mind. 5× ausprobiert"},
    {"key": "night_owl", "icon": "🦉", "label": "Nachteule", "hint": "Abend-Aktivität nach 21 Uhr"},
    {"key": "helper", "icon": "💬", "label": "Community-Helfer", "hint": "Mind. 3 hilfreiche Kommentare geschrieben"},
]


def get_badge_specs() -> list[dict]:
    return BADGE_SPECS


def _evaluate_badges(user, profile: CommunityProfile) -> list[dict]:
    existing = list(profile.badges_json or [])
    known = set(existing)
    newly_unlocked: list[dict] = []

    def _unlock(key: str):
        if key not in known:
            known.add(key)
            existing.append(key)
            spec = next((b for b in BADGE_SPECS if b["key"] == key), None)
            if spec:
                newly_unlocked.append(spec)

    if CommunityPost.objects.filter(author=user).exists() or CommunityReaction.objects.filter(user=user, kind="tried").exists():
        _unlock("first_drop")
    if profile.streak_days >= 3 or profile.xp >= 100:
        _unlock("breath_master")
    if CommunityReaction.objects.filter(post__author=user, kind="tried").count() >= 5:
        _unlock("trendsetter")
    if timezone.localtime().hour >= 21 or timezone.localtime().hour < 5:
        _unlock("night_owl")
    if CommunityComment.objects.filter(author=user).count() >= 3:
        _unlock("helper")

    if newly_unlocked:
        profile.badges_json = existing
        profile.save(update_fields=["badges_json"])
    return newly_unlocked


def award_xp(user, points: int, *, touch_streak: bool = False) -> dict:
    if not user or not getattr(user, "is_authenticated", False):
        return {"xp_gained": 0, "total_xp": 0, "level": 1, "level_title": "Neuling", "streak_days": 0, "new_badges": []}
    profile, _ = CommunityProfile.objects.get_or_create(user=user)
    pts = max(0, int(points))
    profile.xp += pts
    today = timezone.localdate()
    if touch_streak or profile.last_activity_date is None:
        if profile.last_activity_date == today:
            if profile.streak_days == 0:
                profile.streak_days = 1
        elif profile.last_activity_date == today - timedelta(days=1):
            profile.streak_days += 1
        else:
            profile.streak_days = 1
        profile.last_activity_date = today
    profile.save(update_fields=["xp", "streak_days", "last_activity_date"])
    new_badges = _evaluate_badges(user, profile)
    return {
        "xp_gained": pts,
        "total_xp": profile.xp,
        "level": profile.level,
        "level_title": profile.level_title,
        "xp_in_level": profile.xp_in_level,
        "xp_percent": profile.xp_percent,
        "xp_remaining": profile.xp_remaining,
        "streak_days": profile.streak_days,
        "new_badges": new_badges,
    }


def get_active_challenge_progress(user) -> dict | None:
    ch = CommunityChallenge.objects.filter(is_active=True).first()
    if not ch:
        return None
    done = 0
    if user and getattr(user, "is_authenticated", False):
        since = ch.starts_at
        if ch.action_kind == "tried":
            qs = CommunityReaction.objects.filter(user=user, kind="tried")
            if since:
                qs = qs.filter(created_at__date__gte=since)
            done = qs.count()
        elif ch.action_kind == "post":
            qs = CommunityPost.objects.filter(author=user)
            if since:
                qs = qs.filter(created_at__date__gte=since)
            done = qs.count()
        elif ch.action_kind == "comment":
            qs = CommunityComment.objects.filter(author=user)
            if since:
                qs = qs.filter(created_at__date__gte=since)
            done = qs.count()
        else:
            done = (
                CommunityReaction.objects.filter(user=user, kind="tried").count()
                + CommunityPost.objects.filter(author=user).count()
                + CommunityComment.objects.filter(author=user).count()
            )
    target = max(1, ch.target_count)
    capped = min(done, target)
    return {
        "challenge": ch,
        "done": capped,
        "target": target,
        "percent": int(round((capped / target) * 100)),
        "completed": capped >= target,
    }
