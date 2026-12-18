import pytest
from django.core.management import call_command

from accounts.models import Club
from play_sessions import demo
from play_sessions.models import Rumour, RumourInterest, SessionWrapup

pytestmark = [pytest.mark.story("U637"), pytest.mark.django_db]


def test_rumours_and_wrapup_are_seeded_once():
    call_command("seed_demo")
    assert Rumour.objects.filter(closed=False).count() == 3
    assert Rumour.objects.filter(closed=True).count() == 1
    assert RumourInterest.objects.values("membership").distinct().count() == 2
    wrapup = SessionWrapup.objects.get()
    assert wrapup.session.title == "Ruins of Karth"
    counts = (Rumour.objects.count(), RumourInterest.objects.count(), SessionWrapup.objects.count())
    club = Club.objects.get(slug="demo")
    demo.seed_rumours(club)
    demo.seed_wrapup(club)
    assert (
        Rumour.objects.count(),
        RumourInterest.objects.count(),
        SessionWrapup.objects.count(),
    ) == counts
