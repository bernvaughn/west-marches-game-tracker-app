"""Start a play copy, and the five a day cap."""

from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from play_tracker import start as start_mod
from play_tracker.models import PlayCopy
from play_tracker.panel_play import context as panel_context
from play_tracker.start import CAP, WINDOW, next_allowed, next_from
from play_tracker.state import full_state
from play_tracker.tests import factories
from play_tracker.tracker import snapshot, tracker_for

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner_m(club, player):
    return Membership.objects.get(user=player, club=club)


@pytest.fixture
def wiz(club, owner_m):
    return factories.wizard(club, owner_m)


def _url(club, wiz):
    return reverse("play_tracker:start", args=[club.slug, wiz.pk])


def _sheet(club, wiz):
    return reverse("characters:detail", args=[club.slug, wiz.pk])


@pytest.mark.story("U762")
def test_owner_starts_a_full_copy(club, wiz, login, player):
    response = login(player).post(_url(club, wiz))
    copy = PlayCopy.objects.get(character=wiz)
    assert response.status_code == 302
    assert response["Location"] == reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    snap = snapshot(tracker_for(wiz))
    assert copy.snapshot == snap
    assert copy.state == full_state(snap)
    assert copy.state["spent"] == {}


@pytest.mark.story("U762")
@pytest.mark.parametrize("who", ["game_master", "club_admin"])
def test_gm_and_admin_can_start(club, wiz, login, request, who):
    user = request.getfixturevalue(who)
    assert login(user).post(_url(club, wiz)).status_code == 302
    copy = PlayCopy.objects.get(character=wiz)
    assert copy.started_by == Membership.objects.get(user=user, club=club)


@pytest.mark.story("U762")
def test_other_player_404_and_get_405(club, wiz, login, player, other_player):
    assert login(other_player).post(_url(club, wiz)).status_code == 404
    assert login(player).get(_url(club, wiz)).status_code == 405
    assert not PlayCopy.objects.exists()


@pytest.mark.story("U762")
@pytest.mark.parametrize("field", ["died_on", "archived_at"])
def test_character_that_cannot_act_cannot_start(club, wiz, login, player, field):
    setattr(wiz, field, timezone.now() if field == "archived_at" else timezone.now().date())
    wiz.save()
    client = login(player)
    assert client.post(_url(club, wiz)).status_code == 403
    assert b"Start play" not in client.get(_sheet(club, wiz)).content
    assert not PlayCopy.objects.exists()


@pytest.mark.story("U762")
def test_old_copy_keeps_its_snapshot(club, wiz, login, player):
    client = login(player)
    client.post(_url(club, wiz))
    first = PlayCopy.objects.get()
    before = (first.snapshot, first.state)
    factories.potion(club, wiz)
    client.post(_url(club, wiz))
    first.refresh_from_db()
    second = PlayCopy.objects.exclude(pk=first.pk).get()
    assert (first.snapshot, first.state) == before
    assert second.snapshot != first.snapshot
    keys = [b["key"] for b in second.snapshot["boxes"]]
    assert len(keys) == len(first.snapshot["boxes"]) + 1


@pytest.mark.story("U763")
def test_sixth_start_is_refused(club, wiz, login, player, game_master):
    for i in range(CAP):
        by = Membership.objects.get(user=game_master, club=club) if i % 2 else None
        copy = factories.make_play_copy(wiz, by=by)
        if i == 0:
            copy.deleted_at = timezone.now()
            copy.save()
    client = login(player)
    response = client.post(_url(club, wiz))
    assert response.status_code == 429
    expected = start_mod.local_text(club, next_allowed(wiz))
    assert expected in response.content.decode()
    assert PlayCopy.objects.count() == CAP
    oldest = PlayCopy.objects.order_by("started_at").first()
    oldest.started_at = timezone.now() - WINDOW - timedelta(minutes=1)
    oldest.save()
    assert client.post(_url(club, wiz)).status_code == 302


@pytest.mark.story("U763")
def test_sheet_shows_next_allowed(club, wiz, login, player, django_assert_num_queries):
    for _ in range(CAP):
        factories.make_play_copy(wiz)
    with django_assert_num_queries(1):
        ctx = panel_context(SimpleNamespace(user=player), wiz)
    assert ctx["next_allowed"] is not None and ctx["next_allowed_text"]
    content = login(player).get(_sheet(club, wiz)).content
    assert b"play-next-allowed" in content
    assert b"Start play" not in content


@pytest.mark.story("U763")
def test_sheet_shows_button_under_cap(club, wiz, login, player):
    content = login(player).get(_sheet(club, wiz)).content
    assert b"Start play" in content
    assert b"play-next-allowed" not in content


@pytest.mark.story("U763")
def test_next_from_and_next_allowed(wiz):
    now = timezone.now()
    times = [now - timedelta(hours=h) for h in range(CAP)]
    assert next_from(times[:-1]) is None
    assert next_from(times) == times[-1] + WINDOW
    for t in times:
        PlayCopy.objects.create(character=wiz, started_at=t)
    assert next_allowed(wiz, now=now) == times[-1] + WINDOW
    # A copy exactly 24 hours old no longer counts.
    PlayCopy.objects.filter(started_at=times[-1]).update(started_at=now - WINDOW)
    assert next_allowed(wiz, now=now) is None
