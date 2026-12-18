import pytest
from datetime import timedelta

from play_sessions.models import PlaySession, Wrapup, WrapupData, Rumour, RumourInterest
from play_sessions.demo import seed_wrapup, seed_rumours
from accounts.tests.test_seed_demo import MODELS as ACCOUNTS_MODELS
from accounts.tests.test_seed_demo import seed as accounts_seed


@pytest.mark.story("U625")
def test_play_sessions_demo_rows():
    club = accounts_seed(seed_demo=True)
    seed_wrapup(club)
    seed_rumours(club)

    # Verify wrap-up exists
    session = PlaySession.objects.get(club=club, name="Ruins of Karth")
    assert Wrapup.objects.filter(session=session).exists()

    # Verify rumours exist
    assert Rumour.objects.filter(club=club).count() == 4
    assert RumourInterest.objects.filter(club=club).count() == 2  # only first rumour


@pytest.mark.story("U626")
def test_play_sessions_second_seed_no_change():
    club = accounts_seed(seed_demo=True)
    initial_wrapup = Wrapup.objects.filter(session__name="Ruins of Karth").count()
    initial_rumours = Rumour.objects.filter(club=club).count()
    seed_wrapup(club)
    seed_rumours(club)
    final_wrapup = Wrapup.objects.filter(session__name="Ruins of Karth").count()
    final_rumours = Rumour.objects.filter(club=club).count()
    assert initial_wrapup == final_wrapup
    assert initial_rumours == final_rumours