import secrets

from .models import Club, Membership, Message, SiteFeedback, User, WhitelistEntry

DEMO_LOGINS = [
    ("admin@example.com", "Site admin"),
    ("gm@example.com", "Club admin and game master"),
    ("alice@example.com", "Player"),
    ("bob@example.com", "Player"),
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
        _user("admin@example.com", "Site Admin", password, superuser=True)
    gm = _user("gm@example.com", "Gwen the GM", password)
    Membership.objects.get_or_create(
        user=gm, club=club, defaults={"is_club_admin": True, "is_game_master": True}
    )
    from character_options.services import seed_default_options

    seed_default_options(club)
    for email, name in (("alice@example.com", "Alice"), ("bob@example.com", "Bob")):
        Membership.objects.get_or_create(user=_user(email, name, password), club=club)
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

    return club, password
