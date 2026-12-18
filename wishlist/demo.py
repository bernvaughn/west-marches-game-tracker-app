from wishlist.models import Wish
from wishlist.services import set_wish
from accounts.tests.test_seed_demo import MODELS as ACCOUNTS_MODELS
from accounts.tests.test_seed_demo import seed as accounts_seed


def seed(club):
    # Wish 1: Moonstone amulet (stocked at Wandering Caravan, open this week)
    set_wish(ACCOUNTS_MODELS["aria"], "Moonstone amulet", True)

    # Wish 2: Empty vial (no ShopStock row)
    set_wish(ACCOUNTS_MODELS["aria"], "Empty vial", True)

    return None