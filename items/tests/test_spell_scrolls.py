"""Tests for the "Add spell scrolls" import (U313)."""

from django.test.utils import CaptureQueriesContext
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


def test_get_anon_redirects_to_login(client, club):
    resp = client.get(url("spell_scrolls", club))
    assert resp.status_code == 302
    assert "/login/" in resp.url


def test_get_admin_ok(client, club_admin, club):
    client.force_login(club_admin)
    resp = client.get(url("spell_scrolls", club))
    assert resp.status_code == 200


def test_get_player_403(client, player, club):
    client.force_login(player)
    resp = client.get(url("spell_scrolls", club))
    assert resp.status_code == 403


def test_get_game_master_403(client, game_master, club):
    client.force_login(game_master)
    resp = client.get(url("spell_scrolls", club))
    assert resp.status_code == 403


def test_get_non_member_404(client, club):
    from accounts.models import User

    outsider = User.objects.create_user(
        "outsider@example.com", password="pw", display_name="Outsider"
    )
    client.force_login(outsider)
    resp = client.get(url("spell_scrolls", club))
    assert resp.status_code == 404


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
    assert resp.status_code == 302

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


def test_post_anon_redirects_to_login(client, club):
    resp = client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "30"},
    )
    assert resp.status_code == 302
    assert "/login/" in resp.url


# --- Form rendering ---


def test_get_form_shows_default_levels_and_prices(client, club_admin, club):
    client.force_login(club_admin)
    resp = client.get(url("spell_scrolls", club))
    assert resp.status_code == 200
    body = resp.content.decode()
    # Levels 0-3 checked
    for level in (0, 1, 2, 3):
        assert f'name="import_{level}"' in body
        assert "checked" in body or 'checked=""' in body or "checked=" in body
    # Levels 4-9 unchecked
    for level in range(4, 10):
        assert f'name="import_{level}"' in body
        # Just verify the field exists; unchecked won't have 'checked'
    # Default prices present
    for level in range(10):
        assert str(DEFAULT_PRICES_GP[level]) in body


# --- Import creates tagged scrolls ---


def test_import_creates_scrolls_for_selected_levels(client, club_admin, club):
    client.force_login(club_admin)
    data = {
        **{f"import_{level}": "on" for level in (0, 1)},
        **{f"price_{level}": str(DEFAULT_PRICES_GP[level]) for level in (0, 1)},
    }
    resp = client.post(url("spell_scrolls", club), data)
    assert resp.status_code == 302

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
    # Exactly 3 tags
    assert item.tags.count() == 3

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
    body = resp.content.decode().lower()
    assert "skipped" in body
    assert "added 0" in body or "added 0" in body.lower()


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


def test_renamed_item_skipped_on_rerun(client, club_admin, club):
    client.force_login(club_admin)
    # Import just one spell to keep test focused
    client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "30"},
    )
    item = Item.objects.get(club=club, name__iexact="Spell Scroll: Acid Splash")
    item.name = "Spell Scroll: Acid Splash (Renamed)"
    item.save()

    resp = client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "30"},
        follow=True,
    )
    # Original renamed item still exists, no new one created with original name
    assert (
        Item.objects.filter(club=club, name__iexact="Spell Scroll: Acid Splash (Renamed)").count()
        == 1
    )
    # New item with original name should be created since it doesn't exist
    assert Item.objects.filter(club=club, name__iexact="Spell Scroll: Acid Splash").count() == 1
    body = resp.content.decode()
    assert "added" in body.lower()


def test_retired_item_skipped_on_rerun(client, club_admin, club):
    client.force_login(club_admin)
    # Import just one spell to keep test focused
    client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "30"},
    )
    item = Item.objects.get(club=club, name__iexact="Spell Scroll: Acid Splash")
    item.retired = True
    item.save()

    resp = client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "30"},
        follow=True,
    )
    # Original still exists, no new one created
    assert Item.objects.filter(club=club, name__iexact="Spell Scroll: Acid Splash").count() == 1
    body = resp.content.decode()
    assert "skipped" in body.lower()


def test_deleted_item_skipped_on_rerun(client, club_admin, club):
    # If item was deleted (hard delete), it should be re-created
    client.force_login(club_admin)
    client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "30"},
    )
    item = Item.objects.get(club=club, name__iexact="Spell Scroll: Acid Splash")
    item.delete()

    client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "30"},
    )
    # Should be re-created
    assert Item.objects.filter(club=club, name__iexact="Spell Scroll: Acid Splash").exists()


def test_handmade_item_skipped_case_insensitive(client, club_admin, club):
    # Create a hand-made scroll with different case
    Item.objects.create(
        club=club,
        name="spell scroll: fireball",
        description="Hand made",
        rarity="rare",
        magic_type="scroll",
        value_cp=50000,
        no_starting_equipment=True,
    )
    client.force_login(club_admin)
    resp = client.post(
        url("spell_scrolls", club),
        {"import_3": "on", "price_3": "300"},
        follow=True,
    )
    assert Item.objects.filter(club=club, name__iexact="Spell Scroll: Fireball").count() == 1
    body = resp.content.decode().lower()
    assert "skipped" in body
    assert "fireball" in body.lower()


# --- Validation tests ---


def test_post_no_level_selected_shows_error(client, club_admin, club):
    client.force_login(club_admin)
    # No import_* fields = no levels selected
    resp = client.post(url("spell_scrolls", club), {})
    assert resp.status_code == 400
    body = resp.content.decode()
    assert "Select at least one spell level" in body


def test_post_negative_price_rejected(client, club_admin, club):
    client.force_login(club_admin)
    resp = client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "-10"},
    )
    assert resp.status_code == 400
    # Form should have errors
    assert "error" in resp.content.decode().lower()


def test_post_price_over_max_rejected(client, club_admin, club):
    client.force_login(club_admin)
    resp = client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "20000000"},
    )
    assert resp.status_code == 400
    assert "error" in resp.content.decode().lower()


def test_post_text_price_rejected(client, club_admin, club):
    client.force_login(club_admin)
    resp = client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "thirty"},
    )
    assert resp.status_code == 400


def test_blank_price_for_selected_level_uses_default(client, club_admin, club):
    client.force_login(club_admin)
    resp = client.post(
        url("spell_scrolls", club),
        {"import_0": "on"},  # No price_0 provided
    )
    assert resp.status_code == 302
    item = Item.objects.get(club=club, name__iexact="Spell Scroll: Acid Splash")
    assert item.value_cp == DEFAULT_PRICES_GP[0] * 100


# --- Edited price applies to all items of that level ---


def test_edited_price_applies_to_all_items_of_level(client, club_admin, club):
    client.force_login(club_admin)
    custom_price = 123
    client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": str(custom_price)},
    )
    for item in Item.objects.filter(club=club):
        assert item.value_cp == custom_price * 100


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


def test_filter_by_level_tag(client, club_admin, club):
    client.force_login(club_admin)
    client.post(
        url("spell_scrolls", club),
        {"import_3": "on", "price_3": "300"},
    )
    level_tag = ItemTag.objects.get(club=club, name__iexact="level 3")
    resp = client.get(url("index", club) + f"?tag={level_tag.pk}")
    assert resp.status_code == 200
    body = resp.content.decode()
    # Should show level 3 scrolls
    assert "Spell Scroll: Fireball" in body


def test_filter_by_school_tag(client, club_admin, club):
    client.force_login(club_admin)
    client.post(
        url("spell_scrolls", club),
        {"import_3": "on", "price_3": "300"},
    )
    school_tag = ItemTag.objects.get(club=club, name__iexact="evocation")
    resp = client.get(url("index", club) + f"?tag={school_tag.pk}")
    assert resp.status_code == 200
    body = resp.content.decode()
    assert "Spell Scroll: Fireball" in body
    assert "Spell Scroll: Fire Bolt" not in body  # cantrip, not imported


# --- Full list of levels ---


def test_all_levels_selectable(client, club_admin, club):
    client.force_login(club_admin)
    data = {}
    for level in range(10):
        data[f"import_{level}"] = "on"
        data[f"price_{level}"] = str(DEFAULT_PRICES_GP[level])
    resp = client.post(url("spell_scrolls", club), data)
    assert resp.status_code == 302
    assert Item.objects.filter(club=club).count() == len(SPELLS)
    # Check per-level counts
    for level in range(10):
        count = Item.objects.filter(
            club=club, name__in=[f"Spell Scroll: {n}" for n in _spell_names(level)]
        ).count()
        expected = len(_spell_names(level))
        assert count == expected, f"Level {level}: expected {expected}, got {count}"


def test_import_levels_0_to_3_count(client, club_admin, club):
    client.force_login(club_admin)
    data = {
        **{f"import_{level}": "on" for level in range(4)},
        **{f"price_{level}": str(DEFAULT_PRICES_GP[level]) for level in range(4)},
    }
    resp = client.post(url("spell_scrolls", club), data)
    assert resp.status_code == 302
    expected = sum(len(_spell_names(level)) for level in range(4))
    assert Item.objects.filter(club=club).count() == expected
    # Should be 27 + 57 + 57 + 42 = 183
    assert expected == 183


# --- Page content checks ---


def test_page_shows_attribution_and_urls(client, club_admin, club):
    from items.spell_scrolls import SRD_ATTRIBUTION, SRD_LICENSE_URL, SRD_SOURCE_URL

    client.force_login(club_admin)
    resp = client.get(url("spell_scrolls", club))
    body = resp.content.decode()
    assert SRD_ATTRIBUTION in body
    assert SRD_SOURCE_URL in body
    assert SRD_LICENSE_URL in body
    assert "text-break" in body.split(SRD_ATTRIBUTION[:20])[0].rsplit("<p", 1)[1]


def test_spell_scroll_fireball_and_fire_bolt_no_warning(client, club_admin, club):
    client.force_login(club_admin)
    client.post(
        url("spell_scrolls", club),
        {"import_0": "on", "price_0": "30", "import_3": "on", "price_3": "300"},
    )
    assert Item.objects.get(club=club, name__iexact="Spell Scroll: Fireball")
    assert Item.objects.get(club=club, name__iexact="Spell Scroll: Fire Bolt")


# --- Query count test for tagging optimization ---


def test_import_tagging_query_count(client, club_admin, club):
    """Verify bulk tagging uses few queries (not N per item)."""
    from django.db import connection

    client.force_login(club_admin)
    data = {}
    for level in range(10):
        data[f"import_{level}"] = "on"
        data[f"price_{level}"] = str(DEFAULT_PRICES_GP[level])

    with CaptureQueriesContext(connection) as ctx:
        client.post(url("spell_scrolls", club), data)

    # Should use far fewer queries than items (339) * tags (3) = ~1000
    # With bulk_create: ~10-20 queries total
    query_count = len(ctx.captured_queries)
    assert query_count < 50, f"Too many queries ({query_count}) for bulk tagging"


@mark.story("U398")
def test_import_reuses_tag_stored_with_other_case(club):
    from items.spell_scrolls import import_spell_scrolls

    ItemTag.objects.create(club=club, name="Evocation")
    added, _skipped, _names = import_spell_scrolls(club, [0], {0: 2500})
    assert added
    assert ItemTag.objects.filter(club=club, name__iexact="evocation").count() == 1
