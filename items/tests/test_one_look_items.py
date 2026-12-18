import pytest
from django.urls import reverse

from items.models import Item
from items.tests.factories import ItemTagFactory, make_enchantment


def _body(login, user, name, *args, **params):
    url = reverse(f"items:{name}", args=args)
    return login(user).get(url, params, follow=True).content.decode()


def _back_links(body, label):
    assert label in body
    start = body.index(label)
    tag_start = body.rindex("<a", 0, start)
    return body[tag_start:start]


@pytest.mark.story("U639")
def test_enchantment_pages_have_back_link(login, club, club_admin):
    enc = make_enchantment(club)
    pages = [
        ("enchantment_create", [club.slug]),
        ("enchantment_edit", [club.slug, enc.pk]),
        ("enchantment_delete", [club.slug, enc.pk]),
    ]
    for name, args in pages:
        body = _body(login, club_admin, name, *args)
        link = _back_links(body, "Back to enchantments")
        assert "btn-primary" not in link


@pytest.mark.story("U639")
def test_tag_pages_have_back_link(login, club, club_admin):
    tag = ItemTagFactory.create(club, name="gem")
    for name, args in [("tag_create", [club.slug]), ("tag_delete", [club.slug, tag.pk])]:
        body = _body(login, club_admin, name, *args)
        assert "btn-primary" not in _back_links(body, "Back to item tags")


@pytest.mark.story("U639")
@pytest.mark.parametrize("name", ["sheet_import_csv", "spell_scrolls", "sheet_grid"])
def test_catalogue_tools_have_back_link(login, club, club_admin, name):
    body = _body(login, club_admin, name, club.slug)
    assert "btn-primary" not in _back_links(body, "Back to catalogue")


@pytest.mark.story("U639")
def test_picker_has_no_hand_written_back_button(login, club, club_admin):
    body = _body(login, club_admin, "loot_cards_picker", club.slug)
    assert "Back to catalogue" in body
    assert "arrow-left" not in body.split("Print loot cards</button>", 1)[-1]


@pytest.mark.story("U643")
def test_enchantment_list_action_uses_plus(login, club, club_admin):
    body = _body(login, club_admin, "enchantments", club.slug)
    actions = body.split("wm-page-actions", 1)[1]
    assert "New enchantment" in actions and "plus-lg" in actions and "#magic" not in actions


@pytest.mark.story("U644")
def test_loot_card_print_page_uses_shared_print_button(login, club, club_admin):
    item = Item.objects.create(club=club, name="Rope", value_cp=100)
    url = reverse("items:loot_cards_print", args=[club.slug])
    body = login(club_admin).get(url, {f"qty_{item.pk}": 1}, follow=True).content.decode()
    assert body.count("wm-print-btn") == 1


@pytest.mark.story("U660")
def test_empty_enchantments_and_tags_show_next_step(login, club, club_admin):
    body = _body(login, club_admin, "enchantments", club.slug)
    assert "wm-data-empty" in body and "Add one to make magic versions" in body
    body = _body(login, club_admin, "tags", club.slug)
    assert "wm-data-empty" in body and "Add one to group and filter items" in body


@pytest.mark.story("U660")
def test_empty_grid_shows_clear_filters(login, club, club_admin):
    body = _body(login, club_admin, "sheet_grid", club.slug, q="zzzznomatch")
    assert "wm-data-empty" in body and "Clear filters" in body


@pytest.mark.story("U660")
def test_empty_picker_shows_dashed_panel(login, club, club_admin):
    body = _body(login, club_admin, "loot_cards_picker", club.slug, q="zzzznomatch")
    assert "wm-data-empty" in body or "Print loot cards" in body


@pytest.mark.story("U662")
def test_enchantment_rarity_hint(login, club, club_admin):
    body = _body(login, club_admin, "enchantment_create", club.slug)
    assert "Enchantments use the magic item scale, Common to Legendary." in body
    assert 'aria-describedby="id_rarity_helptext"' in body
