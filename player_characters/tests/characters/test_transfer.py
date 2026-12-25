import datetime

import pytest
from django.urls import reverse

from ledger.models import LedgerEntry
from ledger.services import Line, coin_balance, item_quantities, record
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1458")]


def url(club, character, name="transfer"):
    return reverse(f"characters:{name}", kwargs={"club_slug": club.slug, "pk": character.pk})


@pytest.fixture
def funded(club, character, item, second_item, game_master):
    record(
        character,
        "award",
        [Line(coins=500), Line(item=item, quantity=3), Line(item=second_item, quantity=2)],
        note="start",
        date=datetime.date(2025, 1, 1),
        actor=game_master,
    )
    return character


def payload(target=None, items=(), cp="", note="why", **extra):
    data = {
        "note": note,
        "coins_cp": cp,
        "target": target.pk if target else "",
        "items-TOTAL_FORMS": "3",
        "items-INITIAL_FORMS": "0",
        "items-MIN_NUM_FORMS": "0",
        "items-MAX_NUM_FORMS": "3",
        **extra,
    }
    for i in range(3):
        item, qty = items[i] if i < len(items) else (None, "")
        data[f"items-{i}-item"] = item.pk if item else ""
        data[f"items-{i}-quantity"] = qty
    return data


def moves(character):
    return LedgerEntry.objects.filter(character=character, kind="transfer")


@pytest.mark.parametrize("who", ["game_master", "club_admin"])
def test_move_coins_and_items(
    request, login, club, funded, other_character, item, second_item, who
):
    user = request.getfixturevalue(who)
    c = login(user)
    data = payload(other_character, [(item, 2), (second_item, 1)], cp=200)
    r = c.post(url(club, funded), data)
    assert r.status_code == 302
    assert r["Location"] == url(club, funded, "detail")
    assert coin_balance(funded) == 300
    assert coin_balance(other_character) == 200
    assert item_quantities(other_character)[item.pk] == 2
    assert item_quantities(funded)[second_item.pk] == 1
    assert moves(funded).get().note == "why"
    assert moves(other_character).get().note == "why"
    page = c.get(r["Location"])
    assert "Moved from Aria to Borin." in page.content.decode()


def test_player_gets_no_form_or_link(login, player, club, funded, other_character):
    c = login(player)
    assert c.get(url(club, funded)).status_code == 403
    assert c.post(url(club, funded), payload(other_character, cp=1)).status_code == 403
    sheet = c.get(url(club, funded, "detail")).content.decode()
    assert url(club, funded) not in sheet


def test_page_has_downtime_note_and_no_downtime_field(login, game_master, club, funded):
    r = login(game_master).get(url(club, funded))
    assert "Downtime points stay with the character." in r.content.decode()
    assert not [name for name in r.context["form"].fields if "downtime" in name]


def test_target_choices_skip_dead_and_archived(
    login, game_master, club, funded, other_character, second_character
):
    from django.utils import timezone

    second_character.died_on = timezone.localdate()
    second_character.save()
    other_character.archived_at = timezone.now()
    other_character.save()
    form = login(game_master).get(url(club, funded)).context["form"]
    assert not form.fields["target"].queryset.exists()


def test_target_choices_include_living_only(
    login, game_master, club, funded, other_character, foreign_character
):
    form = login(game_master).get(url(club, funded)).context["form"]
    names = {c.name for c in form.fields["target"].queryset}
    assert "Borin" in names
    assert "Aria" not in names
    assert "Fenn" not in names


@pytest.mark.parametrize(
    "build",
    [
        lambda t, i: payload(t, [(i, 1)], note=""),
        lambda t, i: payload(t),
        lambda t, i: payload(t, [(i, 99)]),
        lambda t, i: payload(None, [(i, 1)]),
    ],
)
def test_errors_write_nothing(login, game_master, club, funded, other_character, item, build):
    before = LedgerEntry.objects.count()
    r = login(game_master).post(url(club, funded), build(other_character, item))
    assert r.status_code == 200
    assert LedgerEntry.objects.count() == before


@pytest.fixture
def dead(funded):
    funded.died_on = datetime.date(2025, 2, 1)
    funded.save()
    return funded


def test_dead_source_reads_pass_on(login, game_master, club, dead):
    c = login(game_master)
    assert "Pass on" in c.get(url(club, dead, "detail")).content.decode()
    page = c.get(url(club, dead)).content.decode()
    assert "Pass on" in page and "Remove instead" in page


def test_dead_source_can_pass_on(login, game_master, club, dead, other_character, item):
    r = login(game_master).post(url(club, dead), payload(other_character, [(item, 1)], cp=50))
    assert r.status_code == 302
    assert coin_balance(other_character) == 50
    assert item_quantities(other_character)[item.pk] == 1


def test_dead_source_remove(login, game_master, club, dead, item):
    r = login(game_master).post(url(club, dead), payload(None, [(item, 1)], cp=50, action="remove"))
    assert r.status_code == 302
    entry = LedgerEntry.objects.filter(character=dead, kind="consumed").get()
    assert entry.note == "why"
    assert coin_balance(dead) == 450


def test_living_source_remove_refused(login, game_master, club, funded, item):
    before = LedgerEntry.objects.count()
    r = login(game_master).post(url(club, funded), payload(None, [(item, 1)], action="remove"))
    assert r.status_code == 200
    assert LedgerEntry.objects.count() == before


def test_history_pages(login, game_master, club, funded, other_character, item):
    c = login(game_master)
    c.post(url(club, funded), payload(other_character, [(item, 1)]))
    src = c.get(reverse("ledger:character_history", args=[club.slug, funded.pk]))
    assert "Moved to Borin" in strip_tokens(src.content.decode())
    dst = c.get(reverse("ledger:character_history", args=[club.slug, other_character.pk]))
    assert "Moved from Aria" in strip_tokens(dst.content.decode())
