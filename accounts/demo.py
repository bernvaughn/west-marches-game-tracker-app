import secrets

from django.conf import settings
from django.utils import timezone

from .models import Club, Membership, Message, NavPin, Plan, SiteFeedback, User, WhitelistEntry

DEMO_LOGINS = [
    ("admin@example.com", "Site admin"),
    ("gm@example.com", "Club admin and game master"),
    ("alice@example.com", "Player"),
    ("bob@example.com", "Player"),
    ("cara@example.com", "Player, no character yet"),
]

GM_PINS = [
    "accounts:review_inbox",
    "play_sessions:calendar",
    "characters:bulk_award",
    "shops:manage_list",
]


def _user(email, name, password, superuser=False):
    user = User.objects.filter(email=email).first()
    if user:
        return user
    make = User.objects.create_superuser if superuser else User.objects.create_user
    return make(email, password=password, display_name=name, must_change_password=False)


def seed(*, usable_passwords=True, site_admin=True):
    password = secrets.token_urlsafe(16) if usable_passwords else None
    club, _ = Club.objects.get_or_create(slug="demo", defaults={"name": "Demo Marches"})
    if site_admin:
        admin = _user("admin@example.com", "Site Admin", password, superuser=True)
        if club.owner_id is None:
            if admin.plan != Plan.UNLIMITED:
                admin.plan = Plan.UNLIMITED
                admin.save(update_fields=["plan"])
            club.owner = admin
            club.save(update_fields=["owner"])
    gm = _user("gm@example.com", "Gwen the GM", password)
    Membership.objects.get_or_create(
        user=gm, club=club, defaults={"is_club_admin": True, "is_game_master": True}
    )
    from character_options.services import seed_default_options

    seed_default_options(club)
    for email, name in (("alice@example.com", "Alice"), ("bob@example.com", "Bob")):
        Membership.objects.get_or_create(user=_user(email, name, password), club=club)
    # Cara has no character, so her home page shows the welcome card.
    Membership.objects.get_or_create(user=_user("cara@example.com", "Cara", password), club=club)
    alice = Membership.objects.get(user__email="alice@example.com", club=club)
    from player_characters.models import Character

    aria, _ = Character.objects.get_or_create(club=club, owner=alice, name="Aria Windrunner")
    msg, _ = Message.objects.get_or_create(
        club=club,
        sender=alice,
        body="I think Gwen forgot the silver ring from the goblin cave.",
        defaults={"character": aria},
    )
    Message.objects.get_or_create(
        club=club,
        sender=alice,
        kind=Message.Kind.STOCK_REQUEST,
        body="I want to be able to buy some super cool armor!",
        defaults={"character": aria},
    )
    handled, _ = Message.objects.get_or_create(
        club=club,
        sender=Membership.objects.get(user__email="bob@example.com", club=club),
        body="Can Tilda buy holy water in town?",
        defaults={"status": Message.Status.HANDLED},
    )
    if not handled.reply:
        handled.reply = "Yes. Old Marta keeps two flasks at The Rusty Lantern."
        handled.replied_by = gm
        handled.replied_at = timezone.now()
        handled.save(update_fields=["reply", "replied_by", "replied_at"])
    if msg.character_id is None:
        msg.character = aria
        msg.save(update_fields=["character"])

    # SiteFeedback for U114 demo (site-level bug report)
    SiteFeedback.objects.get_or_create(
        user=User.objects.get(email="alice@example.com"),
        club=club,
        kind=SiteFeedback.Kind.BUG,
        body="The character sheet tooltip flickers on mobile.",
        defaults={"page_url": "/c/demo/", "status": SiteFeedback.Status.OPEN},
    )

    # U133 demo: a pending whitelist entry so the People page whitelist is not empty.
    WhitelistEntry.objects.get_or_create(club=club, email="newplayer@example.com")

    # U572 demo: the GM has four pinned links on the club home.
    for position, url_name in enumerate(GM_PINS):
        NavPin.objects.get_or_create(
            membership=Membership.objects.get(user=gm, club=club),
            url_name=url_name,
            defaults={"position": position},
        )

    return club, password


def seed_deactivated_member(club, password):
    """Add Dana, a member who left the club, so the People "Deactivated" state has a row.

    Skipped in the demo site: sandbox seeding renames only DEMO_LOGINS emails.
    A re-run leaves her alone, so an admin's Reactivate survives.
    """
    if settings.DEMO_MODE:
        return
    from .views.people import deactivate_membership

    dana = _user("dana@example.com", "Dana", password)
    membership, created = Membership.objects.get_or_create(user=dana, club=club)
    if not created:
        return
    gm = User.objects.get(email="gm@example.com")
    deactivate_membership(
        club,
        membership,
        by=gm,
        reason=Membership.Reason.LEFT,
        note="Moved to a weekday table in another town.",
    )


def seed_invites(club):
    """Seed a live and an expired invite link and one person waiting to join.

    Invite links are off in the demo site, so nothing is seeded then.
    """
    from datetime import timedelta

    from django.utils import timezone

    from .invites import create_link, links_enabled, request_to_join
    from .models import ClubInviteLink, JoinRequest

    if not links_enabled():
        return
    gm = User.objects.get(email="gm@example.com")
    live = ClubInviteLink.objects.filter(club=club, label="Discord #recruiting").first()
    if live is None:
        live = create_link(club, created_by=gm, days=30, label="Discord #recruiting")
    if not ClubInviteLink.objects.filter(club=club, label="Autumn one-shot sign-up").exists():
        old = create_link(club, created_by=gm, days=1, label="Autumn one-shot sign-up")
        now = timezone.now()
        ClubInviteLink.objects.filter(pk=old.pk).update(
            created_at=now - timedelta(days=9), expires_at=now - timedelta(days=2)
        )
    if not ClubInviteLink.objects.filter(club=club, label="Friends of the table").exists():
        create_link(club, created_by=gm, days=7, label="Friends of the table", auto_approve=True)
    rowan = User.objects.filter(email="rowan@example.com").first()
    if rowan is None:
        rowan = User.objects.create_user(
            "rowan@example.com", password=None, display_name="Rowan", must_change_password=False
        )
    if not JoinRequest.objects.filter(club=club, user=rowan).exists():
        request_to_join(live, rowan)


def seed_join_sheet(club):
    """Give the club a join sheet line. A saved line and its examples stay as they are."""
    from . import join_sheet
    from .models import ClubPosterSettings

    row = ClubPosterSettings.objects.filter(club=club).first()
    if row and row.tagline:
        return
    examples = row.examples if row and isinstance(row.examples, dict) else {}
    join_sheet.save_choices(
        club, tagline="Explore the wild marches, one session at a time.", examples=examples
    )
