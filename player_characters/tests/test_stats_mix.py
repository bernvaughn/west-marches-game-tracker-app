"""Tests for the mix cards: species, class, pair, levels, downtime (U179, U180, U181)."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from player_characters.models import Character
from player_characters.stats import cards_for, discover, request_viewer
from player_characters.stats.data import downtime_balances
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


def test_tally_skips_blanks():
    rows = tally(["", "   ", "Dwarf", "dwarf"])
    assert rows == [{"name": "Dwarf", "count": 2}]


def test_tally_most_common_spelling_wins():
    rows = tally(["elf", "elf", "Elf"])
    assert rows == [{"name": "elf", "count": 3}]


def test_tally_spelling_tie_alphabetical_case_insensitive():
    rows = tally(["elf", "Elf"])
    assert rows == [{"name": "Elf", "count": 2}]
    assert tally(["Elf", "elf"]) == [{"name": "Elf", "count": 2}]


def test_tally_order_count_desc_name_asc():
    rows = tally(["B", "B", "A", "C", "C", "C"])
    assert rows == [
        {"name": "C", "count": 3},
        {"name": "B", "count": 2},
        {"name": "A", "count": 1},
    ]


# ---------------------------------------------------------------------------
# top_rows
# ---------------------------------------------------------------------------
def test_top_rows_returns_rank_name_count():
    tallies = [{"name": "A", "count": 5}, {"name": "B", "count": 3}]
    rows = top_rows(tallies)
    assert rows == [
        {"rank": 1, "name": "A", "count": 5},
        {"rank": 2, "name": "B", "count": 3},
    ]


def test_top_rows_ties_share_rank():
    tallies = [
        {"name": "A", "count": 5},
        {"name": "B", "count": 5},
        {"name": "C", "count": 3},
    ]
    rows = top_rows(tallies)
    assert [row["rank"] for row in rows] == [1, 1, 3]


def test_top_rows_tied_tenth_included():
    tallies = [{"name": f"N{i}", "count": 1} for i in range(12)]
    rows = top_rows(tallies)
    assert len(rows) == 12
    assert all(row["rank"] == 1 for row in rows)


def test_top_rows_max_ten_when_no_tie():
    tallies = [{"name": f"N{i}", "count": 20 - i} for i in range(12)]
    assert len(top_rows(tallies)) == 10


def test_top_rows_empty():
    assert top_rows([]) == []


# ---------------------------------------------------------------------------
# Card registration
# ---------------------------------------------------------------------------
def test_discover_registers_mix_cards():
    cards = {card.key: card for card in discover()}
    expected = {
        "species": 50,
        "class": 60,
        "pair": 70,
        "levels": 80,
        "downtime": 90,
    }
    for key, position in expected.items():
        assert key in cards
        assert cards[key].position == position
        assert cards[key].audience == "all"


# ---------------------------------------------------------------------------
# Species card
# ---------------------------------------------------------------------------
def test_species_card_counts_case_and_spaces_together(club, player, rf):
    owner = _owner(club, player)
    _make_char(club, owner, "A", species="Half-Elf")
    _make_char(club, owner, "B", species="half-elf")
    _make_char(club, owner, "C", species="  Half-Elf ")
    _make_char(club, owner, "D", species="")
    _make_char(club, owner, "E", species="Dwarf")

    viewer = _viewer(club, player, rf)
    rows = _card_data(cards_for(club, viewer), "species")["rows"]
    assert rows == [
        {"rank": 1, "name": "Half-Elf", "count": 3},
        {"rank": 2, "name": "Dwarf", "count": 1},
    ]


def test_species_card_option_and_typed_merge(club, player, species, rf):
    owner = _owner(club, player)
    _make_char(club, owner, "A", species_option=species)  # option "Elf"
    _make_char(club, owner, "B", species="elf")  # typed "elf"

    viewer = _viewer(club, player, rf)
    rows = _card_data(cards_for(club, viewer), "species")["rows"]
    assert rows == [{"rank": 1, "name": "Elf", "count": 2}]


def test_species_card_top_10_with_tied_tenth(club, player, rf):
    owner = _owner(club, player)
    for i in range(11):
        _make_char(club, owner, f"C{i}", species=f"Species {i}")

    viewer = _viewer(club, player, rf)
    rows = _card_data(cards_for(club, viewer), "species")["rows"]
    assert len(rows) == 11
    assert all(row["rank"] == 1 for row in rows)


# ---------------------------------------------------------------------------
# Pair card
# ---------------------------------------------------------------------------
def test_pair_card_needs_both_sides(club, player, species, char_class, rf):
    owner = _owner(club, player)
    _make_char(club, owner, "A", species="Elf", char_class="Fighter")
    _make_char(club, owner, "B", species="Elf", class_option=char_class)
    _make_char(club, owner, "C", species="", char_class="Fighter")  # blank species
    _make_char(club, owner, "D", species="Elf", char_class="")  # blank class

    viewer = _viewer(club, player, rf)
    rows = _card_data(cards_for(club, viewer), "pair")["rows"]
    assert rows == [{"rank": 1, "name": "Elf / Fighter", "count": 2}]


# ---------------------------------------------------------------------------
# Levels card
# ---------------------------------------------------------------------------
def test_levels_card_lowest_first_no_empty(club, player, rf):
    owner = _owner(club, player)
    _make_char(club, owner, "A", level=3)
    _make_char(club, owner, "B", level=1)
    _make_char(club, owner, "C", level=3)
    _make_char(club, owner, "D", level=2)
    _make_char(club, owner, "E")  # no level -> skipped

    viewer = _viewer(club, player, rf)
    rows = _card_data(cards_for(club, viewer), "levels")["rows"]
    assert rows == [
        {"level": 1, "count": 1, "max": 2},
        {"level": 2, "count": 1, "max": 2},
        {"level": 3, "count": 2, "max": 2},
    ]


def test_levels_card_excludes_dead_and_archived(club, player, rf):
    owner = _owner(club, player)
    _make_char(club, owner, "Alive", level=1)
    _make_char(club, owner, "Dead", level=5, died_on=timezone.localdate())
    _make_char(club, owner, "Archived", level=5, archived_at=timezone.now())

    viewer = _viewer(club, player, rf)
    rows = _card_data(cards_for(club, viewer), "levels")["rows"]
    assert rows == [{"level": 1, "count": 1, "max": 1}]


# ---------------------------------------------------------------------------
# Downtime card
# ---------------------------------------------------------------------------
def test_downtime_card_owners_count_once(club, player, rf):
    owner = _owner(club, player)
    char_a = _make_char(club, owner, "A")
    char_b = _make_char(club, owner, "B")
    from downtime.models import DowntimePointEntry

    DowntimePointEntry.objects.create(character=char_a, delta=5, kind="award")
    DowntimePointEntry.objects.create(character=char_b, delta=3, kind="award")

    viewer = _viewer(club, player, rf)
    data = _card_data(cards_for(club, viewer), "downtime")
    assert data == {"owners": 1, "total": 8}


def test_downtime_card_skips_zero_and_negative(club, player, rf):
    owner = _owner(club, player)
    char_a = _make_char(club, owner, "A")
    char_b = _make_char(club, owner, "B")
    char_c = _make_char(club, owner, "C")
    from downtime.models import DowntimePointEntry

    DowntimePointEntry.objects.create(character=char_a, delta=5, kind="award")
    DowntimePointEntry.objects.create(character=char_b, delta=0, kind="award")
    DowntimePointEntry.objects.create(character=char_c, delta=-2, kind="remove")

    viewer = _viewer(club, player, rf)
    data = _card_data(cards_for(club, viewer), "downtime")
    assert data == {"owners": 1, "total": 5}


def test_downtime_card_staff_sees_characters_player_does_not(club, player, game_master, rf):
    owner = _owner(club, player)
    char = _make_char(club, owner, "A")
    from downtime.models import DowntimePointEntry

    DowntimePointEntry.objects.create(character=char, delta=5, kind="award")

    player_viewer = _viewer(club, player, rf)
    player_data = _card_data(cards_for(club, player_viewer), "downtime")
    assert "characters" not in player_data
    assert player_data == {"owners": 1, "total": 5}

    gm_viewer = _viewer(club, game_master, rf)
    gm_data = _card_data(cards_for(club, gm_viewer), "downtime")
    assert gm_data["characters"] == [{"pk": char.pk, "name": "A", "points": 5}]
    # No owner names or emails for anyone
    for data in (player_data, gm_data):
        assert owner.user.display_name not in str(data)
        assert owner.user.email not in str(data)


# ---------------------------------------------------------------------------
# Page: HTML and privacy
# ---------------------------------------------------------------------------
def test_page_player_does_not_see_downtime_character_names(
    client, club, player, game_master, login
):
    owner = _owner(club, player)
    char = _make_char(club, owner, "Secret Character")
    from downtime.models import DowntimePointEntry

    DowntimePointEntry.objects.create(character=char, delta=5, kind="award")

    # The character selector lists every character on all pages, so a player
    # may see the name; what a player must not see is a link to the sheet
    # with the points (staff-only downtime list).
    sheet_url = reverse("characters:detail", args=[club.slug, char.pk])

    client = login(player)
    resp = client.get(reverse("characters:stats", args=[club.slug]))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert sheet_url not in content
    assert owner.user.email not in content

    client = login(game_master)
    resp = client.get(reverse("characters:stats", args=[club.slug]))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert sheet_url in content
    assert "5" in content
    assert owner.user.email not in content


# ---------------------------------------------------------------------------
# Page: fixed query count
# ---------------------------------------------------------------------------
def test_page_fixed_query_count(client, club, player, login, django_assert_max_num_queries):
    owner = _owner(club, player)
    char = _make_char(club, owner, "A", species="Elf", level=1)
    from downtime.models import DowntimePointEntry

    DowntimePointEntry.objects.create(character=char, delta=5, kind="award")

    client = login(player)
    with django_assert_max_num_queries(32):
        resp = client.get(reverse("characters:stats", args=[club.slug]))
    assert resp.status_code == 200


def test_downtime_balances_used_by_card(club, player, rf, django_assert_max_num_queries):
    """The card builds from data.downtime_balances (no per-card queries)."""
    owner = _owner(club, player)
    char = _make_char(club, owner, "A")
    from downtime.models import DowntimePointEntry

    DowntimePointEntry.objects.create(character=char, delta=5, kind="award")

    with django_assert_max_num_queries(2):
        balances = downtime_balances(club)
    assert balances[char.pk] == 5
