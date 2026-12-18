import pytest

from wishlist.models import Wish
from wishlist.services import set_wish
from accounts.tests.test_seed_demo import MODELS as ACCOUNTS_MODELS
from accounts.tests.test_seed_demo import seed as accounts_seed


@pytest.mark.story("U625")
def test_wishlist_demo_rows():
    club = accounts_seed(seed_demo=True)
    set_wish(ACCOUNTS_MODELS["aria"], "Moonstone amulet", True)
    set_wish(ACCOUNTS_MODELS["aria"], "Empty vial", True)

    assert Wish.objects.filter(user=ACCOUNTS_MODELS["aria"]).count() == 2


@pytest.mark.story("U626")
def test_wishlist_second_seed_no_change():
    club = accounts_seed(seed_demo=True)
    initial_count = Wish.objects.filter(user=ACCOUNTS_MODELS["aria"]).count()
    set_wish(ACCOUNTS_MODELS["aria"], "Moonstone amulet", True)
    set_wish(ACCOUNTS_MODELS["aria"], "Empty vial", True)
    final_count = Wish.objects.filter(user=ACCOUNTS_MODELS["aria"]).count()
    assert initial_count == final_count