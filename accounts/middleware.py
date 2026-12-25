from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.views import redirect_to_login
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse

from core.request_memo import memo

from . import activity
from .models import Club, Membership
from .passwords import temporary_password_expired


class ClubMiddleware:
    """Resolve /c/<club_slug>/ into request.club and request.membership."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.club = None
        request.membership = None
        user = request.user
        if user.is_authenticated and temporary_password_expired(user):
            logout(request)
            messages.error(
                request, "Your temporary password has expired. Ask for a new sign-in link."
            )
            return redirect("login")
        if user.is_authenticated and user.must_change_password:
            allowed = {reverse(n) for n in ("password_change", "password_change_done", "logout")}
            static_prefix = "/" + settings.STATIC_URL.lstrip("/")
            if request.path not in allowed and not request.path.startswith(static_prefix):
                return redirect("password_change")
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        slug = view_kwargs.get("club_slug")
        if slug is None:
            return None
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        club = Club.objects.filter(slug=slug).first()
        if club is None:
            raise Http404("No such club")
        membership = Membership.objects.filter(user=request.user, club=club).first()
        if membership is None and not request.user.is_superuser:
            raise Http404("No such club")
        if membership is not None and membership.deactivated_at is not None:
            if not request.user.is_superuser:
                return render(
                    request,
                    "accounts/clubs/deactivated.html",
                    {"closed_club": club, "membership": membership},
                    status=403,
                )
            membership = None
        request.club = club
        request.membership = membership
        if club.archived_at is not None:
            match = getattr(request, "resolver_match", None)
            if getattr(match, "view_name", None) != "accounts:club_restore":
                from django.utils import timezone

                from .views.club_archive import can_manage_archive

                delete_on = club.delete_on
                can_restore = can_manage_archive(request.user, club) and timezone.now() < delete_on
                request.club = None
                request.membership = None
                return render(
                    request,
                    "accounts/clubs/archived.html",
                    {"archived_club": club, "delete_on": delete_on, "can_restore": can_restore},
                    status=410,
                )
        if membership is not None:
            activity.touch(membership, club)
        memo(("membership", request.user.pk, club.pk), lambda: membership)
        return None


class FeatureMiddleware:
    """Refuse URLs for disabled features.

    Runs after ClubMiddleware. Sets request.club_features for every view.
    If the matched URL belongs to a disabled feature, returns the "turned off"
    page with HTTP 404. Club admins and site admins see a link to Settings > Features.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        # Get the resolver match
        resolver_match = getattr(request, "resolver_match", None)
        if resolver_match is None:
            return None

        # Determine the club for this request
        club = getattr(request, "club", None)

        # If no club from ClubMiddleware (public URLs), try to resolve from URL
        if club is None:
            club = self._resolve_public_club(resolver_match, request)

        # Set club_features on the request for all views
        from .features import enabled_features

        request.club_features = frozenset(enabled_features(club))

        # Check if this URL maps to a feature
        from .features import feature_for_match

        feature_key = feature_for_match(resolver_match)
        if feature_key is None:
            return None  # Not a toggled feature URL

        # Find the blocking feature: the URL owner's own switch first, then
        # the first disabled requirement of that feature (e.g., newsletter
        # URLs are refused with the Sessions page when sessions is off).
        from .features import FEATURES_BY_KEY, feature_enabled, feature_off_context, url_enabled

        blocking_key = None
        if club is not None:
            if not url_enabled(club, resolver_match.view_name):
                blocking_key = feature_key
            else:
                for required_key in FEATURES_BY_KEY[feature_key].requires:
                    if not feature_enabled(club, required_key):
                        blocking_key = required_key
                        break

        if blocking_key is not None:
            # Feature (or a requirement) is disabled for this club
            context = feature_off_context(club, blocking_key)

            # Check if user is club admin or site admin
            is_admin = False
            if request.user.is_authenticated:
                if request.user.is_superuser:
                    is_admin = True
                elif club is not None:
                    membership = getattr(request, "membership", None)
                    if membership and membership.is_club_admin:
                        is_admin = True

            # Render the feature-off page
            settings_url = None
            if is_admin and club is not None and not context["plan_locked"]:
                settings_url = reverse("accounts:club_settings", args=[club.slug]) + "#features"

            return render(
                request,
                "accounts/feature_off.html",
                {**context, "is_admin": is_admin, "settings_url": settings_url},
                status=404,
            )

        return None

    def _resolve_public_club(self, resolver_match, request):
        """Resolve the club for public URLs that have no club_slug."""
        from .features import _club_for_public_resolver

        return _club_for_public_resolver(resolver_match, request)
