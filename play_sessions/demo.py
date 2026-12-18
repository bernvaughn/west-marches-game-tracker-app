from play_sessions.models import PlaySession, Wrapup, WrapupData, Rumour, RumourInterest
from play_sessions.services import (
    save_wrapup,
    seed_quests,
    seed_maps,
    seed_quests,
    seed_rumours,
)
from accounts.tests.test_seed_demo import MODELS as ACCOUNTS_MODELS
from accounts.tests.test_seed_demo import seed as accounts_seed
from datetime import timedelta


def seed_wrapup(club):
    # Session "Ruins of Karth" (2 days ago)
    session = PlaySession.objects.get_or_create(
        club=club,
        name="Ruins of Karth",
        defaults={"duration_days": 2},
    )
    # Skip if wrap-up already exists
    if Wrapup.objects.filter(session=session).exists():
        return

    # Save wrap-up data
    wrapup_data = WrapupData(
        recap="Aria and Borin survived the Ruins of Karth after a fierce battle.",
        xp={"Aria": 300, "Borin": 300},
        loot=[
            ("Aria", [("coins", 1500), ("wolf_pelt", 2)]),
            ("Borin", [("coins", 1500)]),
        ],
        # No points (downtime counts stay as they are)
    )
    save_wrapup(session, MODELS["gm"], wrapup_data)


def seed_rumours(club):
    # Rumour 1: Lights burn in the Sunken Shrine after dark.
    rumour1 = Rumour.objects.get_or_create(
        club=club,
        text="Lights burn in the Sunken Shrine after dark.",
        defaults={"location": "Sunken Shrine"},
        created_by=MODELS["gm"],
    )
    # Rumour interest for alice and bob
    RumourInterest.objects.get_or_create(club=club, rumour=rumour1, membership=MODELS["alice"])
    RumourInterest.objects.get_or_create(club=club, rumour=rumour1, membership=MODELS["bob"])

    # Rumour 2: The cartographer pays well for new maps.
    rumour2 = Rumour.objects.get_or_create(
        club=club,
        text="The cartographer pays well for new maps.",
        defaults={"quest": "Maps for the Cartographer"},
        created_by=MODELS["gm"],
    )
    # No interests for this rumour

    # Rumour 3: A wolf pack prowls the north road.
    rumour3 = Rumour.objects.get_or_create(
        club=club,
        text="A wolf pack prowls the north road.",
        created_by=MODELS["gm"],
    )
    # No interests for this rumour

    # Rumour 4 (closed): A merchant lost a chest of silver at the ford.
    rumour4 = Rumour.objects.get_or_create(
        club=club,
        text="A merchant lost a chest of silver at the ford.",
        closed=True,
        created_by=MODELS["gm"],
    )
    return None