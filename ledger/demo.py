from ledger.models import LootParcel
from ledger.services import create_loot_parcel
from accounts.tests.test_seed_demo import MODELS as ACCOUNTS_MODELS
from accounts.tests.test_seed_demo import seed as accounts_seed


def _seed_parcels(club):
    # Goblin hoard: 1500 coins, Healing potion x1, Torch x2
    create_loot_parcel(
        club=club,
        name="Goblin hoard",
        coins=1500,
        items=[
            ("Healing potion", 1),
            ("Torch", 2),
        ],
    )
    # Wolf den spoils: 200 coins, Wolf pelt x2
    create_loot_parcel(
        club=club,
        name="Wolf den spoils",
        coins=200,
        items=[
            ("Wolf pelt", 2),
        ],
    )


def seed(club):
    _seed_parcels(club)
    return None