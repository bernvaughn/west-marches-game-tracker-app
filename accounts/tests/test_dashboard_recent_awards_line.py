"""The Latest awards line merges repeated items and reads as one clean list (story U2356)."""

import re

import pytest
from django.urls import reverse

from downtime.models import DowntimePointEntry
from items.models import Item
from ledger.models import LedgerEntry
from ledger.services import Line, record


def _line_text(client, club):
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    html = resp.content.decode()
    m = re.search(r'wm-award-lines">(.*?)</div>', html, re.S)
    assert m, "no award line"
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", m.group(1))).strip()


def _item(club, name):
    return Item.objects.create(club=club, name=name)


@pytest.mark.story("U135")
@pytest.mark.story("U2511")
@pytest.mark.django_db
@pytest.mark.parametrize(
    "points, expected",
    [
        (1, "+1 downtime point"),
        (-1, "-1 downtime point"),
        (2, "+2 downtime points"),
        (-2, "-2 downtime points"),
    ],
)
def test_downtime_point_wording(club, player, character, login, points, expected):
    DowntimePointEntry.objects.create(
        character=character, kind=DowntimePointEntry.Kind.AWARD, delta=points
    )
    assert _line_text(login(player), club) == expected


@pytest.mark.story("U2356")
@pytest.mark.django_db
def test_coins_and_repeated_items_read_clean(club, player, character, login):
    torch, pelt = _item(club, "Torch"), _item(club, "Wolf pelt")
    record(
        character,
        LedgerEntry.Kind.AWARD,
        [
            Line(coins=750),
            Line(item=torch, quantity=1),
            Line(item=pelt, quantity=1),
            Line(item=torch, quantity=2),
        ],
    )
    text = _line_text(login(player), club)
    assert text.endswith(", 3 x Torch, 1 x Wolf pelt")
    assert " ," not in text
    assert text.count("Torch") == 1


@pytest.mark.story("U2356")
@pytest.mark.django_db
def test_items_only_has_no_leading_comma(club, player, character, login):
    torch = _item(club, "Torch")
    record(character, LedgerEntry.Kind.AWARD, [Line(item=torch, quantity=2)])
    assert _line_text(login(player), club) == "2 x Torch"
