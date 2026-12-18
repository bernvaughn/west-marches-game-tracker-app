import pytest

from ledger.models import LootParcel
from ledger.services import create_loot_parcel
from accounts.tests.test_seed_demo import MODELS as ACCOUNTS_MODELS
from accounts.tests.test_seed_demo import seed as accounts_seed


@pytest.mark.story("U625")
def test_ledger_parcels_demo_rows():
    club = accounts_seed(seed_demo=True)
    seed(club)

    parcels = LootParcel.objects.filter(club=club)
    assert parcels.count() == 2

    # Check Goblin hoard contents
    goblin = parcels.get(name="Goblin hoard")
    assert goblin.coins == 1500
    assert goblin.items.filter(name="Healing potion").count() == 1
    assert goblin.items.filter(name="Torch").count() == 2

    # Check Wolf den spoils
    wolf = parcels.get(name="Wolf den spoils")
    assert wolf.coins == 200
    assert wolf.items.filter(name="Wolf pelt").count() == 2


@pytest.mark.story("U626")
def test_ledger_parcels_second_seed_no_change():
    club = accounts_seed(seed_demo=True)
    initial_count = LootParcel.objects.filter(club=club).count()
    seed(club)
    final_count = LootParcel.objects.filter(club=club).count()
    assert initial_count == final_count