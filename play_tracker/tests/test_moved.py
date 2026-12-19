import dataclasses

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from play_tracker import moved
from play_tracker.models import PlayCopyChange
from play_tracker.templatetags.play_moved import play_moved
from play_tracker.tests import factories
from play_tracker.tracker import tracker_for

pytestmark = [pytest.mark.django_db, pytest.mark.story("U769")]

HEADING = "Your sheet has changed since this play copy started"


@pytest.fixture
def owner_m(club, player):
    return Membership.objects.get(user=player, club=club)


@pytest.fixture
def wiz(club, owner_m):
    return factories.wizard(club, owner_m)


def _page(login, user, club, copy):
    return login(user).get(reverse("play_tracker:play_copy", args=[club.slug, copy.pk]))


def test_unchanged_sheet(club, wiz, login, player):
    copy = factories.make_play_copy(wiz)
    assert moved.changes(copy) == []
    assert HEADING not in _page(login, player, club, copy).content.decode()


def test_level_up(wiz):
    copy = factories.make_play_copy(wiz)
    wiz.level = 6
    wiz.save()
    lines = moved.changes(copy)
    assert "Level 5 → 6" in lines
    assert any(line.startswith("Hit dice d8") for line in lines)
    assert any("level slots" in line for line in lines)


def test_max_hp(wiz):
    copy = factories.make_play_copy(wiz)
    live = tracker_for(wiz)
    copy.snapshot = {**copy.snapshot, "max_hp": 31}
    assert "Max HP 31 → 38" in moved.changes(copy, tracker=dataclasses.replace(live, max_hp=38))
    copy.snapshot = {**copy.snapshot, "max_hp": None}
    assert "Max HP none → 38" in moved.changes(copy, tracker=dataclasses.replace(live, max_hp=38))


def test_feature_uses(wiz):
    copy = factories.make_play_copy(wiz)
    feature = factories.feature_with_uses(wiz, "long", name="Second Wind")
    assert "Second Wind uses 0 → 2" in moved.changes(copy)
    copy2 = factories.make_play_copy(wiz)
    live = tracker_for(wiz)
    gone = dataclasses.replace(live, boxes=tuple(b for b in live.boxes if b.kind != "feature_use"))
    assert "Second Wind uses 2 → 0" in moved.changes(copy2, tracker=gone)
    assert feature.pk


def test_pact_magic(club, owner_m):
    lock = factories.warlock(club, owner_m)
    copy = factories.make_play_copy(lock)
    live = tracker_for(lock)

    def with_pact(**kw):
        boxes = tuple(
            dataclasses.replace(b, **kw) if b.kind == "pact_slot" else b for b in live.boxes
        )
        return dataclasses.replace(live, boxes=boxes)

    pact = next(b for b in live.boxes if b.kind == "pact_slot")
    lines = moved.changes(copy, tracker=with_pact(count=pact.count + 1))
    assert f"{pact.label} slots {pact.count} → {pact.count + 1}" in lines
    lines = moved.changes(copy, tracker=with_pact(label="Pact Magic, 9th level"))
    assert f"{pact.label} {pact.count} → Pact Magic, 9th level {pact.count}" in lines


def test_items_do_not_count(club, wiz):
    copy = factories.make_play_copy(wiz)
    factories.potion(club, wiz)
    assert moved.changes(copy) == []


def test_page_shows_warning_to_owner_and_gm(club, wiz, login, player, game_master):
    copy = factories.make_play_copy(wiz)
    wiz.level = 6
    wiz.save()
    start = reverse("play_tracker:start", args=[club.slug, wiz.pk])
    for user in (player, game_master):
        html = _page(login, user, club, copy).content.decode()
        assert HEADING in html and "Level 5 → 6" in html
        assert f'method="post" action="{start}"' in html


def test_no_warning_when_character_cannot_act(club, wiz, login, player):
    copy = factories.make_play_copy(wiz)
    wiz.level = 6
    wiz.died_on = timezone.now().date()
    wiz.save()
    assert HEADING not in _page(login, player, club, copy).content.decode()


def test_tag_empty_for_deleted_copy(wiz):
    copy = factories.make_play_copy(wiz)
    wiz.level = 6
    wiz.save()
    assert play_moved(copy, True)
    copy.deleted_at = timezone.now()
    assert play_moved(copy, True) == []


def test_get_writes_nothing(club, wiz, login, player):
    copy = factories.make_play_copy(wiz)
    wiz.level = 6
    wiz.save()
    snap, state = dict(copy.snapshot), dict(copy.state)
    _page(login, player, club, copy)
    copy.refresh_from_db()
    assert copy.snapshot == snap and copy.state == state
    assert PlayCopyChange.objects.count() == 0
