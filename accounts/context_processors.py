from django.conf import settings
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme

from .features import enabled_features
from .models import Club, SiteSettings


def valid_donate_url():
    """Return donate_url if it's a same-site HTTPS URL, else empty string."""
    donate_url = SiteSettings.load().donate_url
    if donate_url and url_has_allowed_host_and_scheme(
        donate_url, allowed_hosts=settings.ALLOWED_HOSTS, require_https=True
    ):
        return donate_url
    return ""


def clubs(request):
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        user_clubs = []
    elif user.is_superuser:
        user_clubs = Club.objects.filter(archived_at__isnull=True)
    else:
        user_clubs = Club.objects.filter(
            memberships__user=user,
            memberships__deactivated_at__isnull=True,
            archived_at__isnull=True,
        ).distinct()
    club = getattr(request, "club", None)
    return {
        "user_clubs": user_clubs,
        "club": club,
        "club_features": frozenset(enabled_features(club)),
        "donate_url": valid_donate_url(),
    }


def app_name(request):
    return {
        "APP_NAME": settings.APP_NAME,
        "APP_TAGLINE": settings.APP_TAGLINE,
        "SITE_COPYRIGHT_YEAR": timezone.localdate().year,  # not a club date: site copyright year
        "APP_VERSION": settings.APP_VERSION,
    }
