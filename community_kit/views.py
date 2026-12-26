from pathlib import Path
from urllib.parse import quote

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .gamification import award_xp, get_active_challenge_progress, get_badge_specs
from .models import (
    CommunityChallenge,
    CommunityComment,
    CommunityPost,
    CommunityProfile,
    CommunityReaction,
    CommunitySettings,
    CommunitySubscription,
)


AUDIO_EXTS = {".mp3", ".ogg", ".wav", ".m4a", ".mp4", ".flac", ".aac"}
ALLOWED_SOUND_ROOTS = ("sounds", "scents/audio")

BREATHING_CHOICES = [
    ("relax", "Entspannungs-Atmung (4-7-8)"),
    ("box", "Box Breathing (4-4-4-4)"),
    ("active", "Aktivierende Atmung (2-1-2)"),
    ("coherent", "Kohärentes Atmen (5-5)"),
    ("triangle", "Dreiecks-Atmung (4-4-4)"),
    ("samavritti", "Gleichmäßige Atmung (4-4)"),
    ("wimhof", "Wim Hof / Power-Atmung"),
    ("heartbeat", "Herzschlag (Doppel-Puls)"),
    ("pulsing", "Klassischer Musikpuls (75 bpm)"),
    ("fast_beat", "Elektro-Beat (120 bpm)"),
    ("slow_glow", "Aura-Drift (Hypnotisches Glühen)"),
]
VISUALIZER_CHOICES = [
    ("cosmic", "✨ Cosmic (WebGL Butterchurn)"),
    ("organic", "🌊 Organisch (Bild & 2D Aura)"),
    ("butterchurn", "Butterchurn WebGL (Audio-Visualizer)"),
    ("2d", "2D Aura (Sanfter Lichtpuls)"),
]
DISPLAY_CHOICES = [
    ("text_icon", "Text mit Icon"),
    ("icon_only", "Nur Icon"),
    ("hidden", "Ausblenden"),
]
POSITION_CHOICES = [
    ("top_left", "Oben Links"),
    ("top_center", "Oben Mitte"),
    ("top_right", "Oben Rechts"),
    ("middle_left", "Mitte Links"),
    ("middle_center", "Mitte"),
    ("middle_right", "Mitte Rechts"),
    ("bottom_left", "Unten Links"),
    ("bottom_center", "Unten Mitte"),
    ("bottom_right", "Unten Rechts"),
]
POSITION_MATRIX = [
    ("top_left", "Oben Links", "bi-arrow-up-left"),
    ("top_center", "Oben Mitte", "bi-arrow-up"),
    ("top_right", "Oben Rechts", "bi-arrow-up-right"),
    ("middle_left", "Mitte Links", "bi-arrow-left"),
    ("middle_center", "Mitte", "bi-record-circle"),
    ("middle_right", "Mitte Rechts", "bi-arrow-right"),
    ("bottom_left", "Unten Links", "bi-arrow-down-left"),
    ("bottom_center", "Unten Mitte", "bi-arrow-down"),
    ("bottom_right", "Unten Rechts", "bi-arrow-down-right"),
]


def _list_library_sounds() -> dict[str, list[dict]]:
    media_root = Path(getattr(settings, "MEDIA_ROOT", "")).resolve()
    media_url = (getattr(settings, "MEDIA_URL", "/media/") or "/media/").rstrip("/")
    grouped: dict[str, list[dict]] = {}
    if not media_root.is_dir():
        return grouped
    for sub in ALLOWED_SOUND_ROOTS:
        base = (media_root / sub).resolve()
        if not base.is_dir():
            continue
        for f in sorted(base.rglob("*")):
            if not f.is_file() or f.suffix.lower() not in AUDIO_EXTS:
                continue
            rel = f.relative_to(media_root).as_posix()
            sub_rel = f.relative_to(base)
            if sub == "scents/audio":
                group = "Duft-Audios (scents)"
            elif len(sub_rel.parts) > 1:
                group = sub_rel.parts[0]
            else:
                group = "Allgemein"
            grouped.setdefault(group, []).append({
                "rel_path": rel,
                "label": f.stem.replace("-", " ").replace("_", " "),
                "url": f"{media_url}/{quote(rel, safe='/')}",
            })
    return grouped


def _resolve_valid_library_audio(rel_path: str) -> str:
    cleaned = (rel_path or "").strip().replace("\\", "/").lstrip("/")
    if not cleaned or ".." in cleaned.split("/"):
        return ""
    if not any(cleaned.startswith(prefix + "/") for prefix in ALLOWED_SOUND_ROOTS):
        return ""
    media_root = Path(getattr(settings, "MEDIA_ROOT", "")).resolve()
    target = (media_root / cleaned).resolve()
    try:
        target.relative_to(media_root)
    except ValueError:
        return ""
    if not target.is_file() or target.suffix.lower() not in AUDIO_EXTS:
        return ""
    return target.relative_to(media_root).as_posix()


def _notify_user(user, topic: str, title: str, message: str, link: str):
    try:
        from notify_kit.services import send_notification
        send_notification(user=user, title=title[:140], message=message[:500], level="info", link=link, topic=topic)
    except Exception:
        pass


def _get_or_create_profile(user) -> CommunityProfile:
    prof, _ = CommunityProfile.objects.get_or_create(user=user)
    return prof


def _layout_context(request, force_internal: bool = False) -> dict:
    if not force_internal and not request.user.is_authenticated:
        try:
            from django.apps import apps
            if apps.is_installed("site_kit"):
                from site_kit.views import _public_base_context
                ctx = _public_base_context(request)
                ctx["base_template"] = "site_kit/layouts/public.html"
                return ctx
        except Exception:
            pass
    return {"base_template": "design_studio/layouts/base.html"}


def feed_view(request):
    cfg = CommunitySettings.get_solo()
    if not cfg.allow_public_read and not request.user.is_authenticated:
        return redirect("auth_kit:login")

    q = (request.GET.get("q") or "").strip()
    tab = (request.GET.get("tab") or "all").strip()
    qs = (
        CommunityPost.objects.filter(is_published=True)
        .select_related("author")
        .prefetch_related("comments")
        .annotate(
            like_count=Count("reactions", filter=Q(reactions__kind="like"), distinct=True),
            tried_count=Count("reactions", filter=Q(reactions__kind="tried"), distinct=True),
        )
    )

    if tab == "popular":
        qs = qs.order_by("-tried_count", "-like_count", "-created_at")
    elif tab == "following" and request.user.is_authenticated:
        followed_ids = CommunitySubscription.objects.filter(follower=request.user).values_list("author_id", flat=True)
        qs = qs.filter(author_id__in=followed_ids)
    elif tab == "mine" and request.user.is_authenticated:
        qs = (
            CommunityPost.objects.filter(author=request.user)
            .select_related("author")
            .prefetch_related("comments")
            .annotate(
                like_count=Count("reactions", filter=Q(reactions__kind="like"), distinct=True),
                tried_count=Count("reactions", filter=Q(reactions__kind="tried"), distinct=True),
            )
        )

    if q:
        q_clean = q.lstrip("#")
        qs = qs.filter(
            Q(title__icontains=q_clean)
            | Q(body__icontains=q_clean)
            | Q(details__icontains=q_clean)
            | Q(tags__icontains=q_clean)
        )

    posts_list = list(qs[:60])
    author_ids = {p.author_id for p in posts_list}
    profiles_by_user = {
        cp.user_id: cp for cp in CommunityProfile.objects.filter(user_id__in=author_ids).select_related("user")
    }
    for p in posts_list:
        prof = profiles_by_user.get(p.author_id)
        if not prof:
            prof = _get_or_create_profile(p.author)
            profiles_by_user[p.author_id] = prof
        p.author_profile = prof

    my_profile = _get_or_create_profile(request.user) if request.user.is_authenticated else None
    following_ids = set(
        CommunitySubscription.objects.filter(follower=request.user).values_list("author_id", flat=True)
    ) if request.user.is_authenticated else set()
    user_liked_ids = set(
        CommunityReaction.objects.filter(user=request.user, kind="like", post__in=posts_list).values_list("post_id", flat=True)
    ) if request.user.is_authenticated and posts_list else set()
    user_tried_ids = set(
        CommunityReaction.objects.filter(user=request.user, kind="tried", post__in=posts_list).values_list("post_id", flat=True)
    ) if request.user.is_authenticated and posts_list else set()

    top_creators = list(
        CommunityProfile.objects.select_related("user").order_by("-xp", "-streak_days", "id")[:5]
    )
    challenges = list(CommunityChallenge.objects.filter(is_active=True)[:5])

    ctx = _layout_context(request)
    ctx.update({
        "cfg": cfg,
        "posts": posts_list,
        "q": q,
        "tab": tab,
        "my_profile": my_profile,
        "following_ids": following_ids,
        "user_liked_ids": user_liked_ids,
        "user_tried_ids": user_tried_ids,
        "active_challenge": get_active_challenge_progress(request.user),
        "challenges": challenges,
        "top_creators": top_creators,
        "all_badges": get_badge_specs(),
        "post_count": CommunityPost.objects.filter(is_published=True).count(),
        "member_count": CommunityProfile.objects.count(),
        "comment_count": CommunityComment.objects.count(),
    })
    return render(request, "community_kit/feed.html", ctx)


def post_detail_view(request, pk):
    cfg = CommunitySettings.get_solo()
    if not cfg.allow_public_read and not request.user.is_authenticated:
        return redirect("auth_kit:login")
    post = get_object_or_404(
        CommunityPost.objects.select_related("author").prefetch_related("comments__author"),
        pk=pk,
    )
    author_profile = _get_or_create_profile(post.author)
    comments_list = list(post.comments.all())
    c_user_ids = {c.author_id for c in comments_list}
    c_profiles = {
        cp.user_id: cp for cp in CommunityProfile.objects.filter(user_id__in=c_user_ids).select_related("user")
    }
    for c in comments_list:
        c.author_profile = c_profiles.get(c.author_id) or _get_or_create_profile(c.author)

    is_following = (
        request.user.is_authenticated
        and CommunitySubscription.objects.filter(follower=request.user, author=post.author).exists()
    )
    follower_count = CommunitySubscription.objects.filter(author=post.author).count()
    like_count = CommunityReaction.objects.filter(post=post, kind="like").count()
    tried_count = CommunityReaction.objects.filter(post=post, kind="tried").count()
    user_liked = request.user.is_authenticated and CommunityReaction.objects.filter(user=request.user, post=post, kind="like").exists()
    user_tried = request.user.is_authenticated and CommunityReaction.objects.filter(user=request.user, post=post, kind="tried").exists()
    more_by_author = list(
        CommunityPost.objects.filter(author=post.author, is_published=True).exclude(pk=post.pk)[:3]
    )
    ctx = _layout_context(request)
    ctx.update({
        "cfg": cfg,
        "post": post,
        "comments": comments_list,
        "author_profile": author_profile,
        "more_by_author": more_by_author,
        "is_following": is_following,
        "follower_count": follower_count,
        "like_count": like_count,
        "tried_count": tried_count,
        "user_liked": user_liked,
        "user_tried": user_tried,
        "can_edit": request.user.is_authenticated and (request.user == post.author or request.user.is_staff),
    })
    return render(request, "community_kit/post_detail.html", ctx)


@login_required
def post_form_view(request, pk=None):
    cfg = CommunitySettings.get_solo()
    post = get_object_or_404(CommunityPost, pk=pk) if pk else None
    if post and post.author != request.user and not request.user.is_staff:
        return HttpResponseForbidden("Keine Berechtigung.")
    if post is None and cfg.require_access_unlock and not request.user.is_staff:
        prof = _get_or_create_profile(request.user)
        if not prof.is_creator_unlocked:
            ctx = _layout_context(request)
            ctx.update({"cfg": cfg, "profile": prof})
            return render(request, "community_kit/unlock_required.html", ctx, status=403)

    if request.method == "POST":
        is_new = post is None
        if is_new:
            post = CommunityPost(author=request.user)
        post.title = (request.POST.get("title") or "").strip()[:200] or "Unbenannter Beitrag"
        cat = (request.POST.get("category") or "").strip()
        if cat in dict(CommunityPost.CATEGORY_CHOICES):
            post.category = cat
        post.details = (request.POST.get("details") or "").strip()
        post.body = (request.POST.get("body") or "").strip()
        post.tags = (request.POST.get("tags") or "").strip()[:240]
        post.accent_color = (request.POST.get("accent_color") or "").strip()[:16]
        post.source_ref = (request.POST.get("source_ref") or post.source_ref or "").strip()[:120]
        post.is_published = bool(request.POST.get("is_published"))
        if request.FILES.get("image"):
            post.image = request.FILES["image"]
        if request.FILES.get("audio_file"):
            post.audio_file = request.FILES["audio_file"]
        elif request.POST.get("library_audio"):
            valid_rel = _resolve_valid_library_audio(request.POST.get("library_audio"))
            if valid_rel:
                post.audio_file.name = valid_rel
            else:
                messages.error(request, "Ungültiger Sound-Bibliothekspfad.")
                return redirect(request.path)

        custom = dict(post.custom_data_json) if isinstance(post.custom_data_json, dict) else {}
        bp = (request.POST.get("breathing_pattern") or "").strip()
        if bp in dict(BREATHING_CHOICES):
            custom["breathing_pattern"] = bp
        dm = (request.POST.get("display_mode") or "").strip()
        if dm in dict(DISPLAY_CHOICES):
            custom["display_mode"] = dm
        pos = (request.POST.get("position") or "").strip()
        if pos in dict(POSITION_CHOICES):
            custom["position"] = pos
        viz = (request.POST.get("visualizer_mode") or "").strip()
        if viz in dict(VISUALIZER_CHOICES):
            preset = dict(custom.get("custom_aura_preset") or {})
            preset["mode"] = viz
            preset_name = (request.POST.get("preset_name") or "").strip()[:160]
            if preset_name:
                preset["presetName"] = preset_name
            elif "preset_name" in request.POST:
                preset.pop("presetName", None)
            custom["custom_aura_preset"] = preset
        post.custom_data_json = custom
        post.save()

        if is_new and post.is_published:
            xp_res = award_xp(request.user, 30, touch_streak=True)
            detail_url = reverse("community_kit:post_detail", kwargs={"pk": post.pk})
            for sub in CommunitySubscription.objects.filter(author=request.user).select_related("follower"):
                _notify_user(
                    sub.follower,
                    "community.new_post",
                    f"Neuer Beitrag: {post.title}",
                    f"{request.user.get_username()} hat einen neuen Beitrag veröffentlicht.",
                    detail_url,
                )
            messages.success(request, f"{cfg.post_label} „{post.title}“ veröffentlicht! (+{xp_res['xp_gained']} XP)")
        else:
            messages.success(request, f"{cfg.post_label} „{post.title}“ gespeichert.")
        return redirect("community_kit:post_detail", pk=post.pk)

    aura_cfg = post.custom_data_json if (post and isinstance(post.custom_data_json, dict)) else {}
    aura_preset = aura_cfg.get("custom_aura_preset") if isinstance(aura_cfg.get("custom_aura_preset"), dict) else {}
    return render(request, "community_kit/post_form.html", {
        "cfg": cfg,
        "post": post,
        "category_choices": CommunityPost.CATEGORY_CHOICES,
        "source_ref": request.GET.get("source_ref", post.source_ref if post else ""),
        "library_sounds": _list_library_sounds(),
        "breathing_choices": BREATHING_CHOICES,
        "visualizer_choices": VISUALIZER_CHOICES[:2],
        "display_choices": DISPLAY_CHOICES,
        "position_choices": POSITION_CHOICES,
        "position_matrix": POSITION_MATRIX,
        "aura_cfg": aura_cfg,
        "aura_preset": aura_preset,
    })


@login_required
@require_POST
def post_delete_view(request, pk):
    post = get_object_or_404(CommunityPost, pk=pk)
    if post.author != request.user and not request.user.is_staff:
        return HttpResponseForbidden("Keine Berechtigung.")
    title = post.title
    post.delete()
    messages.success(request, f"„{title}“ gelöscht.")
    return redirect("community_kit:feed")


@login_required
@require_POST
def post_comment_view(request, pk):
    post = get_object_or_404(CommunityPost, pk=pk)
    text = (request.POST.get("text") or "").strip()
    emoji = (request.POST.get("reaction_emoji") or "").strip()[:16]
    raw_rating = (request.POST.get("rating") or "").strip()
    rating = int(raw_rating) if raw_rating.isdigit() and 1 <= int(raw_rating) <= 5 else None
    if text:
        CommunityComment.objects.create(
            post=post,
            author=request.user,
            text=text,
            reaction_emoji=emoji,
            rating=rating,
        )
        if post.author != request.user:
            _notify_user(
                post.author,
                "community.new_comment",
                f"Neuer Kommentar zu „{post.title}“",
                f"{request.user.get_username()}: {text[:200]}",
                reverse("community_kit:post_detail", kwargs={"pk": post.pk}),
            )
        xp_res = award_xp(request.user, 10, touch_streak=True)
        messages.success(request, f"Kommentar gespeichert! (+{xp_res['xp_gained']} XP)")
    return redirect("community_kit:post_detail", pk=post.pk)


@login_required
@require_POST
def post_react_view(request, pk):
    post = get_object_or_404(CommunityPost, pk=pk)
    kind = (request.POST.get("kind") or "like").strip()
    if kind not in ("like", "tried"):
        return JsonResponse({"ok": False, "error": "Ungültige Reaktion."}, status=400)

    existing = CommunityReaction.objects.filter(user=request.user, post=post, kind=kind).first()
    xp_info = {"xp_gained": 0, "new_badges": []}
    toast = ""

    if existing:
        existing.delete()
        active = False
    else:
        CommunityReaction.objects.create(user=request.user, post=post, kind=kind)
        active = True
        if kind == "tried":
            xp_info = award_xp(request.user, 15, touch_streak=True)
            if post.author != request.user:
                award_xp(post.author, 15, touch_streak=False)
            toast = "+15 XP · Als ausprobiert markiert!"
        else:
            toast = "Gefällt mir gespeichert."

    like_count = CommunityReaction.objects.filter(post=post, kind="like").count()
    tried_count = CommunityReaction.objects.filter(post=post, kind="tried").count()
    prof = _get_or_create_profile(request.user)
    return JsonResponse({
        "ok": True,
        "kind": kind,
        "active": active,
        "like_count": like_count,
        "tried_count": tried_count,
        "xp_gained": xp_info.get("xp_gained", 0),
        "total_xp": prof.xp,
        "level": prof.level,
        "level_title": prof.level_title,
        "xp_percent": prof.xp_percent,
        "xp_remaining": prof.xp_remaining,
        "streak_days": prof.streak_days,
        "new_badges": xp_info.get("new_badges", []),
        "toast": toast,
    })


@login_required
@require_POST
def toggle_follow_view(request, author_id):
    User = get_user_model()
    author = get_object_or_404(User, pk=author_id)
    if author != request.user:
        sub = CommunitySubscription.objects.filter(follower=request.user, author=author).first()
        if sub:
            sub.delete()
            messages.info(request, f"Abo für {author.get_username()} beendet.")
        else:
            CommunitySubscription.objects.create(follower=request.user, author=author)
            messages.success(request, f"Du folgst jetzt {author.get_username()}.")
    next_url = request.POST.get("next") or request.META.get("HTTP_REFERER") or reverse("community_kit:feed")
    return redirect(next_url)


@login_required
def profile_edit_view(request):
    cfg = CommunitySettings.get_solo()
    profile = _get_or_create_profile(request.user)
    if request.method == "POST":
        profile.display_name = (request.POST.get("display_name") or "").strip()[:100]
        profile.bio = (request.POST.get("bio") or "").strip()
        profile.preset_avatar = (request.POST.get("preset_avatar") or "✨").strip()[:16]
        if request.FILES.get("avatar"):
            profile.avatar = request.FILES["avatar"]
        if request.POST.get("dsgvo_consent") and not profile.dsgvo_consent:
            profile.dsgvo_consent = True
            profile.dsgvo_consented_at = timezone.now()
        profile.save()
        messages.success(request, "Community-Profil gespeichert.")
        return redirect("community_kit:profile_detail", username=request.user.get_username())
    return render(request, "community_kit/profile.html", {
        "cfg": cfg,
        "profile": profile,
        "profile_user": request.user,
        "posts": CommunityPost.objects.filter(author=request.user),
        "is_own": True,
        "edit_mode": True,
        "follower_count": CommunitySubscription.objects.filter(author=request.user).count(),
        "following_count": CommunitySubscription.objects.filter(follower=request.user).count(),
    })


def profile_detail_view(request, username):
    cfg = CommunitySettings.get_solo()
    if not cfg.allow_public_read and not request.user.is_authenticated:
        return redirect("auth_kit:login")
    User = get_user_model()
    target = get_object_or_404(User, username=username)
    profile = _get_or_create_profile(target)
    is_following = (
        request.user.is_authenticated
        and CommunitySubscription.objects.filter(follower=request.user, author=target).exists()
    )
    posts = CommunityPost.objects.filter(author=target, is_published=True)
    if request.user == target:
        posts = CommunityPost.objects.filter(author=target)
    ctx = _layout_context(request)
    ctx.update({
        "cfg": cfg,
        "profile": profile,
        "profile_user": target,
        "posts": posts,
        "is_own": request.user.is_authenticated and request.user == target,
        "edit_mode": False,
        "is_following": is_following,
        "follower_count": CommunitySubscription.objects.filter(author=target).count(),
        "following_count": CommunitySubscription.objects.filter(follower=target).count(),
    })
    return render(request, "community_kit/profile.html", ctx)
