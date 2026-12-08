from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import (
    CommunityComment,
    CommunityPost,
    CommunityProfile,
    CommunitySettings,
    CommunitySubscription,
)


def _notify_user(user, topic: str, title: str, message: str, link: str):
    try:
        from notify_kit.services import send_notification
        send_notification(user=user, title=title[:140], message=message[:500], level="info", link=link, topic=topic)
    except Exception:
        pass


def _get_or_create_profile(user) -> CommunityProfile:
    prof, _ = CommunityProfile.objects.get_or_create(user=user)
    return prof


def feed_view(request):
    cfg = CommunitySettings.get_solo()
    if not cfg.allow_public_read and not request.user.is_authenticated:
        return redirect("auth_kit:login")

    q = (request.GET.get("q") or "").strip()
    tab = (request.GET.get("tab") or "all").strip()
    qs = CommunityPost.objects.filter(is_published=True).select_related("author").prefetch_related("comments")

    if tab == "following" and request.user.is_authenticated:
        followed_ids = CommunitySubscription.objects.filter(follower=request.user).values_list("author_id", flat=True)
        qs = qs.filter(author_id__in=followed_ids)
    elif tab == "mine" and request.user.is_authenticated:
        qs = CommunityPost.objects.filter(author=request.user).select_related("author").prefetch_related("comments")

    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(body__icontains=q) | Q(details__icontains=q) | Q(tags__icontains=q))

    my_profile = _get_or_create_profile(request.user) if request.user.is_authenticated else None
    following_ids = set(
        CommunitySubscription.objects.filter(follower=request.user).values_list("author_id", flat=True)
    ) if request.user.is_authenticated else set()

    return render(request, "community_kit/feed.html", {
        "cfg": cfg,
        "posts": qs[:60],
        "q": q,
        "tab": tab,
        "my_profile": my_profile,
        "following_ids": following_ids,
        "post_count": CommunityPost.objects.filter(is_published=True).count(),
        "member_count": CommunityProfile.objects.count(),
        "comment_count": CommunityComment.objects.count(),
    })


def post_detail_view(request, pk):
    cfg = CommunitySettings.get_solo()
    if not cfg.allow_public_read and not request.user.is_authenticated:
        return redirect("auth_kit:login")
    post = get_object_or_404(
        CommunityPost.objects.select_related("author").prefetch_related("comments__author"),
        pk=pk,
    )
    is_following = (
        request.user.is_authenticated
        and CommunitySubscription.objects.filter(follower=request.user, author=post.author).exists()
    )
    follower_count = CommunitySubscription.objects.filter(author=post.author).count()
    return render(request, "community_kit/post_detail.html", {
        "cfg": cfg,
        "post": post,
        "is_following": is_following,
        "follower_count": follower_count,
        "can_edit": request.user.is_authenticated and (request.user == post.author or request.user.is_staff),
    })


@login_required
def post_form_view(request, pk=None):
    cfg = CommunitySettings.get_solo()
    post = get_object_or_404(CommunityPost, pk=pk) if pk else None
    if post and post.author != request.user and not request.user.is_staff:
        return HttpResponseForbidden("Keine Berechtigung.")

    if request.method == "POST":
        is_new = post is None
        if is_new:
            post = CommunityPost(author=request.user)
        post.title = (request.POST.get("title") or "").strip()[:200] or "Unbenannter Beitrag"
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
        post.save()

        if is_new and post.is_published:
            detail_url = reverse("community_kit:post_detail", kwargs={"pk": post.pk})
            for sub in CommunitySubscription.objects.filter(author=request.user).select_related("follower"):
                _notify_user(
                    sub.follower,
                    "community.new_post",
                    f"Neuer Beitrag: {post.title}",
                    f"{request.user.get_username()} hat einen neuen Beitrag veröffentlicht.",
                    detail_url,
                )
        messages.success(request, f"{cfg.post_label} „{post.title}“ gespeichert.")
        return redirect("community_kit:post_detail", pk=post.pk)

    return render(request, "community_kit/post_form.html", {
        "cfg": cfg,
        "post": post,
        "source_ref": request.GET.get("source_ref", post.source_ref if post else ""),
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
        messages.success(request, "Kommentar gespeichert.")
    return redirect("community_kit:post_detail", pk=post.pk)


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
    return render(request, "community_kit/profile.html", {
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
