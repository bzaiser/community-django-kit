from django.contrib.auth import get_user_model

from .models import CommunityComment, CommunityPost, CommunityProfile, CommunitySettings

try:
    from seed_kit.registry import register_seeder
except ImportError:
    register_seeder = None


def seed_community(count: int = 5, dry_run: bool = False):
    if dry_run:
        return {"community_posts": min(count, 3)}
    CommunitySettings.get_solo()
    User = get_user_model()
    author = User.objects.filter(is_active=True).first()
    if not author:
        return {"community_posts": 0}
    CommunityProfile.objects.get_or_create(user=author, defaults={"display_name": author.get_username(), "bio": "Community-Mitglied", "dsgvo_consent": True})
    samples = [
        ("Abendruhe Lavendel-Orange", "3 Tropfen Lavendel, 2 Tropfen Süßorange, 1 Tropfen Zedernholz", "Ideal für 5 Minuten Box Breathing vor dem Schlafen.", "Entspannung, Abend, Lavendel"),
        ("Fokus-Boost Pfefferminz", "2 Tropfen Pfefferminze, 2 Tropfen Rosmarin, 1 Tropfen Zitrone", "Perfekt für konzentrierte Arbeitsphasen am Nachmittag.", "Fokus, Arbeit, Frische"),
        ("Waldspaziergang-Mix", "3 Tropfen Zirbelkiefer, 2 Tropfen Fichtennadel", "Erdend und beruhigend bei Stress.", "Natur, Ruhe, Wald"),
    ]
    created = 0
    for title, details, body, tags in samples[:max(1, min(count, len(samples)))]:
        post, was_created = CommunityPost.objects.get_or_create(
            author=author,
            title=title,
            defaults={"details": details, "body": body, "tags": tags, "is_published": True},
        )
        if was_created:
            created += 1
            CommunityComment.objects.create(post=post, author=author, text="Tolles Rezept!", reaction_emoji="🌿", rating=5)
    return {"community_posts": created}


if register_seeder:
    register_seeder("community_kit", seed_community, order=45)
