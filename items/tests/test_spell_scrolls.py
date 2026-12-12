"""Tests for the "Add spell scrolls" import (U313)."""

from django.urls import reverse
from pytest import mark

from items.models import Item, ItemTag
from items.spell_scrolls import DEFAULT_PRICES_GP, SPELLS

pytestmark = [mark.django_db, mark.story("U313")]


def url(name, club, *args):
    return reverse(f"items:{name}", args=[club.slug, *args])


def _spell_names(level):
    return [n for n, spell_level, _s in SPELLS if spell_level == level]


# --- Access control ---


def test_get_admin_only(client, club_admin, club):
    client.force_login(club_admin)
    resp = client.get(url("spell_scrolls", club))
    assert resp.status_code == 200


def test_get_never_writes(client, club_admin, club):
    client.force_login(club_admin)
    before = Item.objects.filter(club=club).count()
    client.get(url("spell_scrolls", club))
    assert Item.objects.filter(club=club).count() == before


def test_post_admin_only(client, club_admin, club, player):
    client.force_login(club_admin)
    resp = client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "30"},
    )
    assert resp.status_code in (302, 200)

    client.force_login(player)
    resp = client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "30"},
    )
    assert resp.status_code == 403


def test_post_non_admin_403_never_writes(client, player, club):
    client.force_login(player)
    before = Item.objects.filter(club=club).count()
    resp = client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "30"},
    )
    assert resp.status_code == 403
    assert Item.objects.filter(club=club).count() == before


# --- Import creates tagged scrolls ---


def test_import_creates_scrolls_for_selected_levels(client, club_admin, club):
    client.force_login(club_admin)
    data = {
        **{f"import_{level}": "on" for level in (0, 1)},
        **{f"price_{level}": str(DEFAULT_PRICES_GP[level]) for level in (0, 1)},
    }
    resp = client.post(url("spell_scrolls", club), data)
    assert resp.status_code in (302, 200)

    names = {i.name for i in Item.objects.filter(club=club)}
    expected = {f"Spell Scroll: {n}" for n in _spell_names(0) + _spell_names(1)}
    assert expected <= names
    assert Item.objects.filter(club=club).count() == len(expected)


def test_scroll_fields(client, club_admin, club):
    client.force_login(club_admin)
    client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "30"},
    )
    item = Item.objects.get(club=club, name__iexact="Spell Scroll: Acid Splash")
    assert item.description == "Level 0 evocation."
    assert item.magic_type == "scroll"
    assert item.rarity == "common"
    assert item.value_cp == 30 * 100
    assert item.no_starting_equipment is True


def test_rarity_by_level(client, club_admin, club):
    client.force_login(club_admin)
    level1_name = _spell_names(1)[0]
    level2_name = _spell_names(2)[0]
    level9_name = _spell_names(9)[0]
    client.post(
        url("spell_scrolls", club),
        {
            "import_1": "on",
            "price_1": "50",
            "import_2": "on",
            "price_2": "200",
            "import_9": "on",
            "price_9": "100000",
        },
    )
    l1 = Item.objects.get(club=club, name__iexact=f"Spell Scroll: {level1_name}")
    assert l1.rarity == "common"
    assert l1.value_cp == 50 * 100
    l2 = Item.objects.get(club=club, name__iexact=f"Spell Scroll: {level2_name}")
    assert l2.rarity == "uncommon"
    assert l2.value_cp == 200 * 100
    l9 = Item.objects.get(club=club, name__iexact=f"Spell Scroll: {level9_name}")
    assert l9.rarity == "legendary"
    assert l9.value_cp == 100000 * 100


def test_tags_created_and_reused(client, club_admin, club):
    client.force_login(club_admin)
    client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "30"},
    )
    item = Item.objects.get(club=club, name__iexact="Spell Scroll: Acid Splash")
    tag_names = {t.name.lower() for t in item.tags.all()}
    assert "spell scroll" in tag_names
    assert "cantrip" in tag_names
    assert "evocation" in tag_names

    # Re-run: tags reused, not duplicated.
    client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "30"},
    )
    assert ItemTag.objects.filter(club=club, name__iexact="spell scroll").count() == 1


def test_retired_tag_reused_not_unretired(client, club_admin, club):
    ItemTag.objects.create(club=club, name="evocation", retired=True)
    client.force_login(club_admin)
    client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "30"},
    )
    item = Item.objects.get(club=club, name__iexact="Spell Scroll: Acid Splash")
    tag = ItemTag.objects.get(club=club, name__iexact="evocation")
    assert tag.retired is True
    assert tag in item.tags.all()


# --- Idempotence and skipped report ---


def test_rerun_adds_only_missing(client, club_admin, club):
    client.force_login(club_admin)
    client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "30"},
    )
    first = Item.objects.filter(club=club).count()
    resp = client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "30"},
        follow=True,
    )
    assert Item.objects.filter(club=club).count() == first
    assert "skipped" in resp.content.decode().lower()


def test_edited_item_never_overwritten(client, club_admin, club):
    client.force_login(club_admin)
    client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "30"},
    )
    item = Item.objects.get(club=club, name__iexact="Spell Scroll: Acid Splash")
    item.description = "Admin edited this."
    item.value_cp = 12345
    item.save()

    client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "30"},
    )
    item.refresh_from_db()
    assert item.description == "Admin edited this."
    assert item.value_cp == 12345


# --- Scoping and filtering ---


def test_only_admin_club_changed(client, club_admin, club, other_club):
    client.force_login(club_admin)
    client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "30"},
    )
    assert Item.objects.filter(club=other_club).count() == 0


def test_scrolls_filterable_by_tag(client, club_admin, club):
    client.force_login(club_admin)
    client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "30"},
    )
    scroll_tag = ItemTag.objects.get(club=club, name__iexact="spell scroll")
    resp = client.get(url("index", club) + f"?tag={scroll_tag.pk}")
    assert resp.status_code == 200
    body = resp.content.decode()
    assert "Spell Scroll: Acid Splash" in body


# --- Full list of levels ---


def test_all_levels_selectable(client, club_admin, club):
    client.force_login(club_admin)
    data = {}
    for level in range(10):
        data[f"import_{level}"] = "on"
        data[f"price_{level}"] = str(DEFAULT_PRICES_GP[level])
    resp = client.post(url("spell_scrolls", club), data)
    assert resp.status_code in (302, 200)
    assert Item.objects.filter(club=club).count() == len(SPELLS)
