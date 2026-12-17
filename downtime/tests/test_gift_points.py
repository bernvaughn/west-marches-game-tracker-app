import pytest

from downtime import services
from downtime.models import DowntimePointEntry

pytestmark = [pytest.mark.story("U541"), pytest.mark.django_db]


def test_gift_lowers_points(character, club, game_master):
    services.award(character, 3, by=game_master, club=club)
    [entry] = services.award(character, -2, kind="gift", by=game_master, club=club)
    assert services.balance(character) == 1
    assert entry.get_kind_display() == "Club goal gift"


def test_gift_above_balance_is_refused(character, club, game_master):
    services.award(character, 1, by=game_master, club=club)
    with pytest.raises(services.InsufficientPoints):
        services.award(character, -5, kind="gift", by=game_master, club=club)
    assert DowntimePointEntry.objects.filter(kind="gift").count() == 0
