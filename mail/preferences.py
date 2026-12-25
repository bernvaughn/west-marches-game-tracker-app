"""Email preference utilities (E8/M9).

Provides wants(), unsubscribe_link(), and unsubscribe_extra() for managing
per-membership email preferences and one-click unsubscribe.
"""

from django.conf import settings
from django.urls import reverse

from mail.models import EmailPreference
from mail.tokens import issue


def wants(membership, kind: str) -> bool:
    """Return whether the membership wants emails of the given kind.

    Args:
        membership: The Membership object.
        kind: The email kind ("reminder", "notice").

    Returns:
        True if enabled, False otherwise.
        With no row: reminder and notice default to True.
    """
    try:
        pref = EmailPreference.objects.get(membership=membership, kind=kind)
        return pref.enabled
    except EmailPreference.DoesNotExist:
        # Default: on for reminders and notices.
        return True


def _site_url() -> str:
    site_url = getattr(settings, "SITE_URL", None)
    if not site_url:
        allowed = getattr(settings, "ALLOWED_HOSTS", ["localhost"])
        site_url = f"https://{allowed[0]}" if allowed else "http://localhost"
    return site_url


def unsubscribe_link(user, club, kind: str) -> str:
    """Generate an absolute unsubscribe URL for the given user/club/kind.

    Issues a OneTimeToken with purpose="unsubscribe", TTL 1 year,
    extra={"kind": pref_kind, "membership_id": membership.id} where
    pref_kind is the EmailPreference.Kind value ("reminder", "notice").
    Returns the absolute public URL /mail/unsubscribe/<token>/.
    """
    from accounts.models import Membership

    # Find the membership for this user and club
    membership = Membership.objects.get(user=user, club=club)

    # Map email kind to EmailPreference.Kind
    # "cancel" and "change" both map to "notice" preference
    pref_kind_map = {
        "reminder": "reminder",
        "cancel": "notice",
        "change": "notice",
        "reward_request": "notice",
        "join_request": "notice",
        "newsletter": "newsletter",
        "newsletter_reminder": "newsletter_reminder",
    }
    pref_kind = pref_kind_map.get(kind, kind)

    # Issue a one-year unsubscribe token with kind and membership_id in extra
    raw_token = issue(
        purpose="unsubscribe",
        user=user,
        club=club,
        extra={"kind": pref_kind, "membership_id": membership.id},
    )

    # Build absolute URL from SITE_URL
    return f"{_site_url()}/mail/unsubscribe/{raw_token}/"


def unsubscribe_extra(kind: str):
    """Factory returning an extras function for the unsubscribe footer.

    The returned function appends an unsubscribe line (text and HTML)
    for the given kind. It resolves the membership from context via
    "membership" or "user" + "club".
    """
    # Map email kind to EmailPreference.Kind for checking wants()
    pref_kind_map = {
        "reminder": "reminder",
        "cancel": "notice",
        "change": "notice",
        "reward_request": "notice",
        "join_request": "notice",
        "newsletter_reminder": "newsletter_reminder",
    }
    pref_kind = pref_kind_map.get(kind, kind)

    # Kind display names (use email kind for display)
    kind_names = {
        "reminder": "session reminders",
        "notice": "session notices",
        "join_request": "session and club notices",
        "cancel": "session cancellation notices",
        "change": "session change notices",
        "newsletter": "newsletter emails",
        "newsletter_reminder": "newsletter reminders",
        "digest": "what's-new emails",
        "reward_request": "session and reward notices",
    }
    display = kind_names.get(kind, kind)

    def _extra_fn(context: dict) -> tuple[str, str]:
        # Try to get membership from context
        membership = context.get("membership")
        if membership is None:
            user = context.get("user")
            club = context.get("club")
            if user and club:
                from accounts.models import Membership

                try:
                    membership = Membership.objects.get(user=user, club=club)
                except Membership.DoesNotExist:
                    pass
        text = ""
        html = ""
        if membership is not None and wants(membership, pref_kind):
            link = unsubscribe_link(membership.user, membership.club, kind)
            text = f"\n\nTo stop receiving {display}, unsubscribe here: {link}"
            html = (
                f'\n\n<p style="color: #6b625a; font-size: 13px;">'
                f"To stop receiving <strong>{display}</strong>, "
                f'<a href="{link}" style="color:#b8322e;text-decoration:underline;">'
                f"unsubscribe here</a>."
                f"</p>"
            )

        shown_club = context.get("club")
        if shown_club is None:
            return text, html
        site_url = context.get("site_url") or _site_url()
        path = reverse("mail:preferences", kwargs={"club_slug": shown_club.slug})
        manage = f"{site_url}{path}"
        text += f"\n\nManage all your email settings: {manage}"
        html += (
            f'\n\n<p style="color: #6b625a; font-size: 13px;">'
            f'<a href="{manage}" style="color:#b8322e;text-decoration:underline;">'
            f"Manage all your email settings</a>."
            f"</p>"
        )
        return text, html

    return _extra_fn
