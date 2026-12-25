"""Ledger transfer and remove."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from downtime.models import DowntimePointEntry
from ledger.models import LedgerEntry
from ledger.services import InsufficientFunds, InsufficientItems, Line, coin_balance, record
from ledger.transfers import TransferError, remove, transfer
from player_characters.models import Character
from player_items.models import PlayerNotice
from tests.html_utils import visible_text

pytestmark = [pytest.mark.story("U1458"), pytest.mark.django_db]


@pytest.fixture
def stocked(funded, item):
    record(funded, "award", [Line(item=item, quantity=3)])
    return funded


def go(club, source, target, actor, **kw):
    kw.setdefault("note", "Gift")
    return transfer(club=club, source=source, target=target, actor=actor, **kw)


def test_moves_coins_and_items(club, stocked, other_character, item, game_master):
    out, into = go(
        club,
        stocked,
        other_character,
        game_master,
        coins=300,
        item_lines=[Line(item=item, quantity=2)],
    )
    assert coin_balance(stocked) == 700
    assert coin_balance(other_character) == 300
    assert out.kind == into.kind == LedgerEntry.Kind.TRANSFER
    assert out.other_character == other_character
    assert into.other_character == stocked
    assert out.note == into.note == "Gift"
    assert sum(ln.quantity for ln in into.lines.all()) == 2
    assert sum(ln.quantity for ln in out.lines.all()) == -2


def test_short_source_leaves_balances(club, stocked, other_character, item, game_master):
    with pytest.raises(InsufficientFunds):
        go(club, stocked, other_character, game_master, coins=5000)
    with pytest.raises(InsufficientItems):
        go(club, stocked, other_character, game_master, item_lines=[Line(item=item, quantity=9)])
    assert coin_balance(stocked) == 1000
    assert LedgerEntry.objects.filter(kind="transfer").count() == 0


@pytest.mark.parametrize(
    "kw",
    [{"note": "  "}, {"coins": 0}, {"coins": -5}],
)
def test_bad_input(club, funded, other_character, game_master, kw):
    kw = {"coins": 10, **kw}
    with pytest.raises(TransferError):
        go(club, funded, other_character, game_master, **kw)


def test_zero_quantity_refused(club, funded, other_character, item, game_master):
    with pytest.raises(TransferError):
        go(club, funded, other_character, game_master, item_lines=[Line(item=item, quantity=0)])


def test_same_character(club, funded, game_master):
    with pytest.raises(TransferError):
        go(club, funded, funded, game_master, coins=1)


def test_dead_source(club, funded, other_character, game_master):
    Character.objects.filter(pk=funded.pk).update(died_on=timezone.localdate())
    funded.refresh_from_db()
    with pytest.raises(TransferError):
        go(club, funded, other_character, game_master, coins=10)
    go(club, funded, other_character, game_master, coins=10, allow_dead_source=True)
    assert coin_balance(other_character) == 10


def test_dead_or_archived_target(club, funded, other_character, game_master):
    Character.objects.filter(pk=other_character.pk).update(died_on=timezone.localdate())
    other_character.refresh_from_db()
    with pytest.raises(TransferError):
        go(club, funded, other_character, game_master, coins=10)
    Character.objects.filter(pk=other_character.pk).update(died_on=None, archived_at=timezone.now())
    other_character.refresh_from_db()
    with pytest.raises(TransferError):
        go(club, funded, other_character, game_master, coins=10)


def test_other_club_target(club, funded, other_club, other_player, game_master):
    owner = Membership.objects.create(club=other_club, user=other_player)
    stranger = Character.objects.create(club=other_club, owner=owner, name="Zed")
    with pytest.raises(TransferError):
        go(club, funded, stranger, game_master, coins=10)


def test_remove(club, stocked, item, game_master):
    entry = remove(
        club=club,
        source=stocked,
        coins=100,
        item_lines=[Line(item=item, quantity=1)],
        actor=game_master,
        note="Buried",
    )
    assert entry.kind == LedgerEntry.Kind.CONSUMED
    assert entry.note == "Buried"
    assert coin_balance(stocked) == 900
    with pytest.raises(TransferError):
        remove(club=club, source=stocked, coins=1, actor=game_master, note=" ")
    with pytest.raises(InsufficientFunds):
        remove(club=club, source=stocked, coins=9999, actor=game_master, note="x")


def test_downtime_points_untouched(club, funded, other_character, game_master):
    before = DowntimePointEntry.objects.count()
    go(club, funded, other_character, game_master, coins=10)
    remove(club=club, source=funded, coins=10, actor=game_master, note="x")
    assert DowntimePointEntry.objects.count() == before


def test_owner_notice(club, funded, other_character, game_master):
    go(club, funded, other_character, game_master, coins=10)
    notice = PlayerNotice.objects.get()
    assert notice.kind == PlayerNotice.Kind.GENERIC
    assert notice.character == other_character
    assert "Aria" in notice.text and "Borin" in notice.text


def test_no_notice_for_own_character(club, funded, other_character, other_player):
    go(club, funded, other_character, other_player, coins=10)
    assert PlayerNotice.objects.count() == 0


def test_history_pages(club, funded, other_character, game_master, login):
    go(club, funded, other_character, game_master, coins=10)
    client = login(funded.owner.user)
    page = client.get(reverse("ledger:character_history", args=[club.slug, funded.pk]))
    assert "Moved to Borin" in visible_text(page.content.decode())
    client = login(other_character.owner.user)
    page = client.get(reverse("ledger:character_history", args=[club.slug, other_character.pk]))
    assert "Moved from Aria" in visible_text(page.content.decode())
