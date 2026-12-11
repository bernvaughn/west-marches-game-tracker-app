"""Tests for the mix cards: species, class, pair, levels, downtime (U179, U180, U181)."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from player_characters.models import Character
from player_characters.stats import discover, request_viewer
from player_characters.stats.mix import label, tally, top_rows

pytestmark = [
    pytest.mark.story("U179"),
    pytest.mark.story("U180"),
    pytest.mark.story("U181"),
    pytest.mark.django_db,
]


def _owner(club, user):
    return Membership.objects.get(user=user, club=club)


def _viewer(club, user, rf):
    request = rf.get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.get(user=user, club=club)
    return request_viewer(request)


def _make_char(
    club,
    owner,
    name,
    *,
    species="",
    char_class="",
    level=None,
    species_option=None,
    class_option=None,
    died_on=None,
    archived_at=None,
):
    return Character.objects.create(
        club=club,
        owner=owner,
        name=name,
        species=species,
        char_class=char_class,
        level=level,
        species_option=species_option,
        class_option=class_option,
        died_on=died_on,
        archived_at=archived_at,
    )


def _card_data(cards, key):
    for item in cards:
        if item["card"].key == key:
            return item["data"]
    raise AssertionError(f"card {key!r} not found in {[i['card'].key for i in cards]}")


# ---------------------------------------------------------------------------
# label
# ---------------------------------------------------------------------------
def test_label_typed_wins_over_option(species):
    char = Character(species="  Half-Elf  ", species_option=species)
    assert label(char, "species") == "Half-Elf"


def test_label_option_when_typed_blank(species):
    char = Character(species="", species_option=species)
    assert label(char, "species") == "Elf"


def test_label_blank_when_neither():
    char = Character(species="", species_option=None)
    assert label(char, "species") == ""


def test_label_collapses_spaces():
    char = Character(species="Half   Elf")
    assert label(char, "species") == "Half Elf"


def test_label_char_class_uses_class_option(char_class):
    char = Character(char_class="", class_option=char_class)
    assert label(char, "char_class") == "Fighter"


# ---------------------------------------------------------------------------
# tally
# ---------------------------------------------------------------------------
def test_tally_groups_case_and_spaces():
    rows = tally(["Half-Elf", "half-elf", "Half-Elf   "])
    assert rows == [{"name": "Half-Elf", "count": 3}]


def test_tally_skips_empty_strings():
    rows = tally(["Elf", "", "Elf", "  "])
    assert rows == [{"name": "Elf", "count": 2}]


def test_tally_sorts_by_count_then_name():
    rows = tally(["B", "A", "B", "C", "A", "A"])
    top = top_rows(rows)
    assert top == [
        {"rank": 1, "name": "A", "count": 3},
        {"rank": 2, "name": "B", "count": 2},
        {"rank": 3, "name": "C", "count": 1},
    ]


# ---------------------------------------------------------------------------
# top_rows
# ---------------------------------------------------------------------------
def test_top_rows_returns_top_10():
    rows = tally(["A", "B", "C", "D", "E"])
    top = top_rows(rows)
    assert len(top) == 5
    assert top[0]["rank"] == 1
    assert top[0]["name"] == "A"


def test_top_rows_includes_ties_at_cutoff():
    # Create 11 items with count=2 (tied at the 10th place cutoff)
    # top_n with n=10 should include all 11 because 10th and 11th are tied
    labels = []
    for i in range(11):
        labels.extend([f"Item{i}", f"Item{i}"])
    rows = tally(labels)
    top = top_rows(rows)
    # Should return all 11 because 10th and 11th are tied at count=2
    assert len(top) == 11


def test_top_rows_empty_input():
    assert top_rows([]) == []


def test_top_rows_n_larger_than_input():
    rows = tally(["A", "B"])
    top = top_rows(rows)
    assert len(top) == 2


# ---------------------------------------------------------------------------
# Species card
# ---------------------------------------------------------------------------
def test_species_card_basic(client, club, player, login, species, char_class):
    owner = _owner(club, player)
    _make_char(club, owner, "A", species="Elf", char_class="Fighter", level=1)
    _make_char(club, owner, "B", species="Elf", char_class="Wizard", level=1)
    _make_char(club, owner, "C", species="Human", char_class="Fighter", level=1)

    client = login(player)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    assert resp.status_code == 200
    cards = resp.context["cards"]
    data = _card_data(cards, "species")
    rows = data["rows"]
    assert rows == [
        {"rank": 1, "name": "Elf", "count": 2},
        {"rank": 2, "name": "Human", "count": 1},
    ]


def test_species_card_uses_option_name_when_typed_blank(client, club, player, login, species):
    owner = _owner(club, player)
    _make_char(club, owner, "A", species="", species_option=species, char_class="", level=1)
    _make_char(club, owner, "B", species="", species_option=species, char_class="", level=1)

    client = login(player)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    data = _card_data(resp.context["cards"], "species")
    assert data["rows"] == [{"rank": 1, "name": "Elf", "count": 2}]


def test_species_card_skips_blank(client, club, player, login):
    owner = _owner(club, player)
    _make_char(club, owner, "A", species="", species_option=None, char_class="", level=1)
    _make_char(club, owner, "B", species="Elf", species_option=None, char_class="", level=1)

    client = login(player)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    data = _card_data(resp.context["cards"], "species")
    assert data["rows"] == [{"rank": 1, "name": "Elf", "count": 1}]


def test_species_card_collapses_spaces(client, club, player, login, species):
    owner = _owner(club, player)
    _make_char(club, owner, "A", species="Half   Elf", species_option=None, char_class="", level=1)
    _make_char(club, owner, "B", species="Half-Elf", species_option=None, char_class="", level=1)

    client = login(player)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    data = _card_data(resp.context["cards"], "species")
    assert data["rows"] == [
        {"rank": 1, "name": "Half Elf", "count": 1},
        {"rank": 1, "name": "Half-Elf", "count": 1},
    ]


# ---------------------------------------------------------------------------
# Class card
# ---------------------------------------------------------------------------
def test_class_card_basic(client, club, player, login, char_class):
    owner = _owner(club, player)
    _make_char(club, owner, "A", species="Elf", char_class="Fighter", level=1)
    _make_char(club, owner, "B", species="Human", char_class="Fighter", level=1)
    _make_char(club, owner, "C", species="Elf", char_class="Wizard", level=1)

    client = login(player)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    data = _card_data(resp.context["cards"], "class")
    assert data["rows"] == [
        {"rank": 1, "name": "Fighter", "count": 2},
        {"rank": 2, "name": "Wizard", "count": 1},
    ]


def test_class_card_uses_option_name_when_typed_blank(client, club, player, login, char_class):
    owner = _owner(club, player)
    _make_char(club, owner, "A", species="", char_class="", class_option=char_class, level=1)
    _make_char(club, owner, "B", species="", char_class="", class_option=char_class, level=1)

    client = login(player)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    data = _card_data(resp.context["cards"], "class")
    assert data["rows"] == [{"rank": 1, "name": "Fighter", "count": 2}]


# ---------------------------------------------------------------------------
# Pair card
# ---------------------------------------------------------------------------
def test_pair_card_basic(client, club, player, login, species, char_class):
    owner = _owner(club, player)
    _make_char(club, owner, "A", species="Elf", char_class="Fighter", level=1)
    _make_char(club, owner, "B", species="Elf", char_class="Fighter", level=1)
    _make_char(club, owner, "C", species="Elf", char_class="Wizard", level=1)

    client = login(player)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    data = _card_data(resp.context["cards"], "pair")
    assert data["rows"] == [
        {"rank": 1, "name": "Elf / Fighter", "count": 2},
        {"rank": 2, "name": "Elf / Wizard", "count": 1},
    ]


def test_pair_card_skips_missing_species_or_class(client, club, player, login, species, char_class):
    owner = _owner(club, player)
    _make_char(club, owner, "A", species="Elf", char_class="Fighter", level=1)
    _make_char(club, owner, "B", species="", char_class="Fighter", level=1)
    _make_char(club, owner, "C", species="Elf", char_class="", level=1)

    client = login(player)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    data = _card_data(resp.context["cards"], "pair")
    assert data["rows"] == [{"rank": 1, "name": "Elf / Fighter", "count": 1}]


# ---------------------------------------------------------------------------
# Level card
# ---------------------------------------------------------------------------
def test_level_card_basic(client, club, player, login):
    owner = _owner(club, player)
    _make_char(club, owner, "A", level=1)
    _make_char(club, owner, "B", level=1)
    _make_char(club, owner, "C", level=3)

    client = login(player)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    data = _card_data(resp.context["cards"], "levels")
    assert data["rows"] == [
        {"level": 1, "count": 2, "max": 2},
        {"level": 3, "count": 1, "max": 2},
    ]


def test_level_card_skips_none_level(client, club, player, login):
    owner = _owner(club, player)
    _make_char(club, owner, "A", level=1)
    _make_char(club, owner, "B", level=None)

    client = login(player)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    data = _card_data(resp.context["cards"], "levels")
    assert data["rows"] == [{"level": 1, "count": 1, "max": 1}]


# ---------------------------------------------------------------------------
# Downtime card
# ---------------------------------------------------------------------------
def test_downtime_card_owner_count(client, club, player, login):
    owner = _owner(club, player)
    char = _make_char(club, owner, "A", level=1)
    from downtime.models import DowntimePointEntry

    DowntimePointEntry.objects.create(character=char, delta=5, kind="award")

    client = login(player)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    data = _card_data(resp.context["cards"], "downtime")
    assert data["owners"] == 1
    assert data["total"] == 5


def test_downtime_card_sums_multiple_characters_same_owner(client, club, player, login):
    owner = _owner(club, player)
    char1 = _make_char(club, owner, "A", level=1)
    char2 = _make_char(club, owner, "B", level=1)
    from downtime.models import DowntimePointEntry

    DowntimePointEntry.objects.create(character=char1, delta=5, kind="award")
    DowntimePointEntry.objects.create(character=char2, delta=3, kind="award")

    client = login(player)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    data = _card_data(resp.context["cards"], "downtime")
    assert data["owners"] == 1
    assert data["total"] == 8


def test_downtime_card_excludes_zero(client, club, player, login):
    owner = _owner(club, player)
    char = _make_char(club, owner, "A", level=1)
    from downtime.models import DowntimePointEntry

    DowntimePointEntry.objects.create(character=char, delta=0, kind="award")

    client = login(player)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    data = _card_data(resp.context["cards"], "downtime")
    assert data["owners"] == 0
    assert data["total"] == 0


def test_downtime_card_staff_sees_character_list(client, club, game_master, login, rf):
    owner = _owner(club, game_master)
    char = _make_char(club, owner, "A", level=1)
    from downtime.models import DowntimePointEntry

    DowntimePointEntry.objects.create(character=char, delta=5, kind="award")

    client = login(game_master)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    data = _card_data(resp.context["cards"], "downtime")
    assert data["owners"] == 1
    assert data["total"] == 5
    assert "characters" in data
    assert len(data["characters"]) == 1
    assert data["characters"][0]["name"] == "A"
    assert data["characters"][0]["points"] == 5


def test_downtime_card_player_no_character_list(client, club, player, login, rf):
    owner = _owner(club, player)
    char = _make_char(club, owner, "A", level=1)
    from downtime.models import DowntimePointEntry

    DowntimePointEntry.objects.create(character=char, delta=5, kind="award")

    client = login(player)
    resp = client.get(reverse("characters:stats", args=[club.slug]))

    data = _card_data(resp.context["cards"], "downtime")
    assert "characters" not in data


# ---------------------------------------------------------------------------
# Page: fixed query count
# ---------------------------------------------------------------------------
def test_page_fixed_query_count(client, club, player, login, django_assert_max_num_queries):
    owner = _owner(club, player)
    char = _make_char(club, owner, "A", species="Elf", level=1)
    from downtime.models import DowntimePointEntry

    DowntimePointEntry.objects.create(character=char, delta=5, kind="award")

    client = login(player)
    # Base ~33 + ~10 per living character for todo_count → build_ready (S1 Switch menu)
    with django_assert_max_num_queries(45):
        resp = client.get(reverse("characters:stats", args=[club.slug]))
    assert resp.status_code == 200


def test_downtime_balances_used_by_card(club, player, rf, django_assert_max_num_queries):
    """The card builds from data.downtime_balances (no per-card queries)."""
    owner = _owner(club, player)
    char = _make_char(club, owner, "A")
    from downtime.models import DowntimePointEntry

    DowntimePointEntry.objects.create(character=char, delta=5, kind="award")

    viewer = _viewer(club, player, rf)
    cards = discover(include_private=True)
    downtime_card = next(c for c in cards if c.key == "downtime")

    from player_characters.stats.data import stats_cache

    with stats_cache():
        with django_assert_max_num_queries(2):
            _ = downtime_card.build(club, viewer)
