"""The "First steps" checklist for a new club. Done flags come from data only."""

from django.db.models.functions import Lower
from django.urls import reverse

from .models import ClubInviteLink, JoinRequest, Membership, WhitelistEntry

STEPS = (
    ("settings", "Check the time zone and rules edition", "accounts:club_settings"),
    ("invite", "Invite your players", "accounts:whitelist"),
    ("shop", "Look at your shop", "shops:index"),
    ("session", "Schedule the first session", "play_sessions:session_create"),
    ("downtime", "Add a downtime action", "downtime:action_new"),
    ("starter", "Look over your starter content", "accounts:starter_review"),
)


def _invited_anyone(club):
    if ClubInviteLink.objects.filter(club=club).exists():
        return True
    if JoinRequest.objects.filter(club=club).exists():
        return True
    admin_emails = (
        Membership.objects.filter(club=club, is_club_admin=True)
        .current()
        .annotate(email_lower=Lower("user__email"))
        .values("email_lower")
    )
    if (
        WhitelistEntry.objects.filter(club=club)
        .annotate(email_lower=Lower("email"))
        .exclude(email_lower__in=admin_emails)
        .exists()
    ):
        return True
    return Membership.objects.filter(club=club).current().count() > 1


def step_rows(club):
    """Return one dict per step: key, label, url, done."""
    from downtime.models import DowntimeAction
    from play_sessions.models import PlaySession

    from .models import StarterPiece
    from .starter_review import has_starter_marks

    done = {
        "settings": club.settings_saved_at is not None,
        "invite": _invited_anyone(club),
        "shop": club.shop_checked_at is not None,
        "session": PlaySession.objects.filter(club=club).exists(),
        "downtime": DowntimeAction.objects.filter(club=club, is_starter=False).exists(),
    }
    has_starter = StarterPiece.objects.filter(club=club).exists()
    if has_starter:
        done["starter"] = not has_starter_marks(club)
    return [
        {
            "key": key,
            "label": label,
            "url": reverse(url_name, args=[club.slug]),
            "done": done[key],
        }
        for key, label, url_name in STEPS
        if key != "starter" or has_starter
    ]


def all_done(rows):
    return all(row["done"] for row in rows)
