"""Ledger history stays visible while downtime is off (U234)."""

import pytest
from django.urls import reverse

from accounts.features import set_feature
from downtime.models import DowntimePointEntry
from ledger.services import Line, record

pytestmark = [pytest.mark.django_db, pytest.mark.story("U234")]


def history_url(club, character):
    return reverse("ledger:character_history", args=[club.slug, character.pk])


def _make_entry(character, player):
    return DowntimePointEntry.objects.create(
        character=character,
        delta=3,
        note="Attended Test Session on 15 Jun 2024",
        kind="award",
        created_by=player,
        source="play_session:1",
    )


@pytest.mark.story("U234")
def test_ledger_entries_visible_while_downtime_off(login, player, club, character, item):
    _make_entry(character, player)
    record(
        character,
        "award",
        [Line(item=item, quantity=1)],
        note="Dragon hoard",
        actor=player,
    )

    set_feature(club, "downtime", False)

    html = login(player).get(history_url(club, character)).content.decode()
    assert "Attended Test Session" in html
    assert "Dragon hoard" in html
    assert DowntimePointEntry.objects.filter(character=character).count() == 1


@pytest.mark.story("U234")
def test_downtime_point_entries_survive_toggle(login, player, club, character):
    _make_entry(character, player)
    assert DowntimePointEntry.objects.count() == 1

    set_feature(club, "downtime", False)
    set_feature(club, "downtime", True)

    assert DowntimePointEntry.objects.count() == 1
