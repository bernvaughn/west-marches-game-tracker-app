from datetime import timedelta

from django.utils import timezone

from accounts.models import User
from items.models import Item, ItemTag

from .models import (
    AdventureChoice,
    AdventureOutcome,
    AdventurePrompt,
    DowntimeAction,
    DowntimeEntry,
    DowntimeEntryItem,
    DowntimePointRequest,
    SavingGoal,
)
from .services import award

STARTING_POINTS = {"Aria Windrunner": 2, "Borin Stonefist": 1}


def seed(club):
    from player_characters.models import Character

    gm = User.objects.get(email="gm@example.com")
    for name, points in STARTING_POINTS.items():
        character = Character.objects.get(club=club, name=name)
        if not character.downtime_point_entries.exists():
            award(character, points, "Starting downtime points", by=gm, club=club)
    seed_actions(club)
    seed_weekly_action(club)
    seed_upcoming_action(club)
    seed_adventure(club)
    seed_saving_goal(club)
    seed_point_request(club)


def seed_actions(club):
    action, _ = DowntimeAction.objects.get_or_create(
        club=club,
        name="Work at a bakery",
        defaults={
            "description": "Spend a day kneading dough and see what the baker pays you with.",
            "cost": 1,
            "start_date": timezone.localdate() - timedelta(days=7),
        },
    )
    if action.plain_entries().exists():
        return
    rolling_pin, _ = Item.objects.get_or_create(
        club=club,
        name="Golden rolling pin",
        defaults={
            "description": "A heavy rolling pin cast in gold. The baker's pride.",
            "rarity": "rare",
            "value_cp": 5000,
        },
    )
    bread, _ = Item.objects.get_or_create(
        club=club, name="Loaf of bread", defaults={"description": "A fresh loaf.", "value_cp": 2}
    )
    roll, _ = Item.objects.get_or_create(
        club=club, name="Sweet roll", defaults={"description": "Sticky and warm.", "value_cp": 5}
    )
    # (label, weight, coins in cp, [(item, quantity)])
    table = [
        ("Burned loaf, no pay", 3, 0, []),
        ("A day wage", 5, 50, []),
        ("Good tips", 3, 100, []),
        ("A loaf of bread", 4, 0, [(bread, 1)]),
        ("Two sweet rolls", 3, 0, [(roll, 2)]),
        ("Wage and a loaf", 3, 20, [(bread, 1)]),
        ("A big order", 2, 250, []),
        ("Tips and sweet rolls", 2, 30, [(roll, 3)]),
        ("The baker's thanks", 1, 500, [(bread, 2)]),
        ("The golden rolling pin", 1, 0, [(rolling_pin, 1)]),
    ]
    flavours = {
        "Burned loaf, no pay": "The oven sputters out. The baker sighs and waves you off.",
        "A day wage": "A quiet day of kneading. Honest work.",
        "The golden rolling pin": "The baker presses it into your hands, eyes damp with pride.",
    }
    for order, (label, weight, coins, items) in enumerate(table):
        entry = DowntimeEntry.objects.create(
            action=action,
            label=label,
            weight=weight,
            coins=coins,
            order=order,
            flavour=flavours.get(label, ""),
        )
        for item, quantity in items:
            DowntimeEntryItem.objects.create(entry=entry, item=item, quantity=quantity)


def seed_weekly_action(club):
    """One action that a character can take once a week."""
    action, _ = DowntimeAction.objects.get_or_create(
        club=club,
        name="Stand a night watch",
        defaults={
            "description": "Walk the wall until dawn. The captain pays once a week.",
            "cost": 1,
            "per_week_limit": 1,
            "start_date": timezone.localdate() - timedelta(days=7),
        },
    )
    if not action.plain_entries().exists():
        DowntimeEntry.objects.create(action=action, label="A night's pay", weight=1, coins=30)


def seed_upcoming_action(club):
    """One action that starts in the future, so its page shows the start day."""
    action, _ = DowntimeAction.objects.get_or_create(
        club=club,
        name="Help with the harvest",
        defaults={
            "description": "Bring in the last of the wheat before the first frost.",
            "cost": 1,
            "start_date": timezone.localdate() + timedelta(days=10),
        },
    )
    if not action.plain_entries().exists():
        DowntimeEntry.objects.create(action=action, label="A farmer's thanks", weight=1, coins=20)


def seed_saving_goal(club):
    """Wren saves points for the watchtower. Skipped when she has a goal or cannot save."""
    from player_characters.models import Character

    from . import saving
    from .services import DowntimeError

    wren = Character.objects.filter(club=club, name="Wren Thistledown").first()
    action = DowntimeAction.objects.filter(club=club, name="Explore the old watchtower").first()
    if wren is None or action is None or SavingGoal.objects.filter(character=wren).exists():
        return
    try:
        saving.set_goal(wren, action)
    except DowntimeError:
        pass


def seed_adventure(club):
    """Seed one live demo adventure with item, tag, and ability gates plus a secret award.

    Builds the tree atomically through the contract ORM. Targets are created
    before the choices that reference them. Idempotent: a second run does nothing.
    """
    from django.db import transaction

    with transaction.atomic():
        action, created = DowntimeAction.objects.get_or_create(
            club=club,
            name="Explore the old watchtower",
            defaults={
                "description": "A short delve into the ruins on the hill.",
                "cost": 1,
                "start_date": timezone.localdate() - timedelta(days=7),
            },
        )
        if not created:
            return

        rope = Item.objects.filter(club=club, name="Rope").first()
        metal_tag = ItemTag.objects.filter(club=club, name="metal").first()
        secret_item = Item.objects.filter(club=club, name="Moonstone amulet").first()

        # Create targets (prompts and outcomes) before the choices that reference them.
        p1 = AdventurePrompt.objects.create(
            action=action, text="You reach the old watchtower at dusk.", order=0, is_root=True
        )
        p2 = AdventurePrompt.objects.create(
            action=action,
            text="The door creaks open. Inside is dark.",
            order=1,
        )
        p3 = AdventurePrompt.objects.create(
            action=action, text="You climb high on the wall.", order=3
        )
        p4 = AdventurePrompt.objects.create(
            action=action,
            text="You step inside the tower and see a narrow staircase.",
            order=2,
        )
        p5 = AdventurePrompt.objects.create(
            action=action,
            text="The staircase leads up to a landing with a heavy door.",
            order=4,
        )

        # Define outcomes
        outcome_a = AdventureOutcome.objects.create(action=action)
        outcome_b = AdventureOutcome.objects.create(action=action)
        outcome_c = AdventureOutcome.objects.create(action=action)
        outcome_d = AdventureOutcome.objects.create(action=action)
        outcome_e = AdventureOutcome.objects.create(action=action)

        # Outcome A: normal award plus a secret award (shown=False).
        entry_a1 = DowntimeEntry.objects.create(
            action=action,
            outcome=outcome_a,
            label="Wolf pelts",
            weight=5,
            coins=0,
            order=0,
        )
        DowntimeEntryItem.objects.create(entry=entry_a1, item=rope, quantity=1)
        entry_a2 = DowntimeEntry.objects.create(
            action=action,
            outcome=outcome_a,
            label="A cursed amulet",
            weight=1,
            coins=0,
            order=1,
            shown=False,
        )
        if secret_item is not None:
            DowntimeEntryItem.objects.create(entry=entry_a2, item=secret_item, quantity=1)

        # Outcome B.
        DowntimeEntry.objects.create(
            action=action,
            outcome=outcome_b,
            label="A pile of coins",
            weight=1,
            coins=100,
            order=0,
        )

        # Outcome C.
        DowntimeEntry.objects.create(
            action=action,
            outcome=outcome_c,
            label="A safe crossing",
            weight=1,
            coins=0,
            order=0,
            flavour="The ford is quiet. Nothing follows you across.",
        )

        # Outcome D.
        DowntimeEntry.objects.create(
            action=action,
            outcome=outcome_d,
            label="A broken wall",
            weight=1,
            coins=0,
            order=0,
            flavour="Stones tumble loose under your hands.",
        )

        # Outcome E: weighted table for Rope path (mirrors outcome_a).
        entry_e1 = DowntimeEntry.objects.create(
            action=action,
            outcome=outcome_e,
            label="Wolf pelts",
            weight=5,
            coins=0,
            order=0,
        )
        DowntimeEntryItem.objects.create(entry=entry_e1, item=rope, quantity=1)
        entry_e2 = DowntimeEntry.objects.create(
            action=action,
            outcome=outcome_e,
            label="A cursed amulet",
            weight=1,
            coins=0,
            order=1,
            shown=False,
        )
        if secret_item is not None:
            DowntimeEntryItem.objects.create(entry=entry_e2, item=secret_item, quantity=1)

        # Choices (targets already exist).
        AdventureChoice.objects.create(
            prompt=p1, label="Knock on the door", hint="Ungated", order=0, next_prompt=p2
        )
        AdventureChoice.objects.create(
            prompt=p1,
            label="Climb the wall with rope",
            hint="Needs rope",
            order=1,
            gate_kind="item",
            gate_item=rope,
            next_prompt=p3,
        )
        AdventureChoice.objects.create(
            prompt=p2,
            label="Enter quietly",
            hint="Ungated",
            order=0,
            next_prompt=p4,
            outcome=None,
        )
        AdventureChoice.objects.create(
            prompt=p2,
            label="Force the lock",
            hint="Needs metal",
            order=1,
            gate_kind="tag",
            gate_tag=metal_tag,
            outcome=outcome_b,
        )
        AdventureChoice.objects.create(
            prompt=p3, label="Cross the beam", hint="Ungated", order=0, next_prompt=p5
        )
        AdventureChoice.objects.create(
            prompt=p3,
            label="Smash the wall",
            hint="Needs Strength 14",
            order=1,
            gate_kind="ability",
            gate_ability="strength",
            gate_min=14,
            outcome=outcome_d,
        )

        # New prompt p4 choice
        AdventureChoice.objects.create(
            prompt=p4,
            label="Continue",
            hint="Ungated",
            order=0,
            outcome=outcome_a,
        )
        # New prompt p5 choice (Rope path reaches weighted table after two prompts)
        AdventureChoice.objects.create(
            prompt=p5,
            label="Continue",
            hint="Ungated",
            order=0,
            outcome=outcome_e,
        )


def seed_point_request(club):
    """Add a pending DowntimePointRequest for the navbar indicator demo."""
    from accounts.models import Membership
    from player_characters.models import Character

    bob = Membership.objects.get(club=club, user__email="bob@example.com")
    borin = Character.objects.get(club=club, name="Borin Stonefist")

    # Only create if this exact request doesn't exist
    exists = DowntimePointRequest.objects.filter(
        club=club,
        requested_by=bob,
        status=DowntimePointRequest.Status.PENDING,
        note="Borin earned it at the bakery.",
    ).exists()
    if exists:
        return

    req = DowntimePointRequest.objects.create(
        club=club,
        requested_by=bob,
        points=1,
        note="Borin earned it at the bakery.",
        status=DowntimePointRequest.Status.PENDING,
    )
    req.characters.add(borin)


def seed_cleared_points(club):
    """The GM cleared one past RSVP hold for Borin."""
    from django.utils.formats import date_format

    from accounts.models import Membership
    from play_sessions.core import to_club_local
    from play_sessions.models import PlaySession
    from player_characters.models import Character

    from .models import ClearedHeldPoints

    gm = Membership.objects.filter(club=club, user__email="gm@example.com").first()
    borin = Character.objects.filter(club=club, name="Borin Stonefist").first()
    session = PlaySession.objects.filter(club=club, title="The Frozen Ford").first()
    if not (gm and borin and session):
        return
    local_date = to_club_local(club, session.starts_at).date()
    ClearedHeldPoints.objects.get_or_create(
        club=club,
        source=f"play_session_rsvp:{session.pk}",
        character=borin,
        defaults={
            "character_name": borin.name,
            "line": ClearedHeldPoints.Line.PAST_RSVP,
            "points": 1,
            "reason": f"RSVP for {session.title} on {date_format(local_date, 'DATE_FORMAT')}",
            "cleared_by": gm.user,
        },
    )
