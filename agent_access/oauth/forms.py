import re
from urllib.parse import urlparse

from django import forms
from oauth2_provider.forms import AllowForm
from oauth2_provider.settings import oauth2_settings

from accounts.models import Club, Membership


def connectable_clubs(user):
    """Clubs where the user is a GM, or has an open guest table and a current membership."""
    from play_sessions.table_access import guest_tables

    if user.is_superuser:
        return Club.objects.all().order_by("name")
    pks = set(
        Membership.objects.filter(user=user, is_game_master=True).values_list("club_id", flat=True)
    )
    for membership in Membership.objects.current().filter(user=user).select_related("club"):
        if guest_tables(user, membership.club).exists():
            pks.add(membership.club_id)
    return Club.objects.filter(pk__in=pks).order_by("name")


def validate_redirect_uris(redirect_uris):
    """
    Validate redirect URIs against OAuth2 provider settings.

    Returns a list of error messages (empty if valid).
    """
    errors = []

    if not redirect_uris:
        errors.append("At least one redirect URI is required.")
        return errors

    allowed_schemes = oauth2_settings.ALLOWED_REDIRECT_URI_SCHEMES
    allow_localhost = oauth2_settings.ALLOW_LOCALHOST_LOOPBACK

    for uri in redirect_uris:
        parsed = urlparse(uri)

        # Check scheme
        if parsed.scheme not in allowed_schemes:
            errors.append(
                f"Redirect URI '{uri}' uses scheme '{parsed.scheme}' which is not allowed. "
                f"Allowed schemes: {', '.join(allowed_schemes)}."
            )
            continue

        # Check localhost/loopback
        hostname = parsed.hostname
        is_loopback = hostname in ("127.0.0.1", "::1")
        is_localhost = hostname == "localhost"

        if is_localhost and not allow_localhost:
            errors.append(
                f"Redirect URI '{uri}' uses localhost which is only allowed in development mode."
            )
            continue

        # For loopback IPs, require http scheme (per RFC 8252)
        if is_loopback and parsed.scheme != "http":
            errors.append(f"Loopback redirect URI '{uri}' must use http scheme per RFC 8252.")
            continue

        # Check for fragments (not allowed per RFC 6749)
        if "#" in uri:
            errors.append(
                f"Redirect URI '{uri}' contains a fragment which is not allowed per RFC 6749."
            )
            continue

        # Check for userinfo credentials
        if "@" in parsed.netloc:
            errors.append(
                f"Redirect URI '{uri}' contains userinfo credentials which are not allowed."
            )
            continue

    return errors


CONFLICT = "!conflict"
_MCP_PATH = re.compile(r"^/mcp/([-a-zA-Z0-9_]+)/?$")


def bound_club_slug(request, resources):
    """Return the club slug that the resource URIs name, CONFLICT, or None.

    A resource counts only when its host is this site and its path is /mcp/<slug>.
    """
    slugs = set()
    for resource in resources:
        parts = urlparse(resource)
        if parts.netloc != request.get_host():
            continue
        match = _MCP_PATH.match(parts.path)
        if match:
            slugs.add(match.group(1))
    if len(slugs) > 1:
        return CONFLICT
    return slugs.pop() if slugs else None


class ConsentForm(AllowForm):
    club = forms.ModelChoiceField(queryset=Club.objects.none(), required=False, empty_label=None)

    def __init__(self, *args, user=None, club_slug=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.bound_slug = club_slug
        clubs = connectable_clubs(user)
        if club_slug is not None:
            clubs = clubs.filter(slug=club_slug)
        self.fields["club"].queryset = clubs

    def clean(self):
        data = super().clean()
        if self.bound_slug is not None:
            club = self.fields["club"].queryset.first()
            if data.get("allow") and club is None:
                self.add_error(
                    None,
                    "You are not a game master of this club, "
                    "and you have no open guest table there.",
                )
            data["club"] = club
            self.errors.pop("club", None)
            return data
        if data.get("allow") and not data.get("club") and "club" not in self.errors:
            self.add_error(
                "club", "Pick a club you are a game master of, or where you run a guest table."
            )
        return data
