"""The item grid: edit many items at once."""

import re

import pytest
from django.urls import reverse

from items.models import Item
from items.tests.factories import make_item_tag

pytestmark = pytest.mark.django_db


def grid_url(club, query=""):
    return reverse("items:sheet_grid", args=[club.slug]) + query


def make_items(club, count, **kw):
    return [
        Item.objects.create(club=club, name=f"Thing {n:03d}", value_cp=100 * n, **kw)
        for n in range(1, count + 1)
    ]


def post_data(response, **changes):
    """Build POST data from the hidden and visible fields of a rendered grid."""
    data = {"row": []}
    for row in response.context["rows"]:
        if row["generated"]:
            continue
        pk = row["item"].pk
        data["row"].append(str(pk))
        data[f"{pk}-fp"] = row["fp"]
        for name in ("value", "weight", "rarity", "tags", "armor_base_ac", "armor_dex", "ac_bonus"):
            data[f"{pk}-{name}"] = row["cells"][name]
            data[f"{pk}-{name}-was"] = row["was"][name]
    for key, val in changes.items():
        data[key] = val
    return data


@pytest.mark.story("U597")
def test_get_lists_a_page_and_filters(club, club_admin_client):
    items = make_items(club, 55)
    tag = make_item_tag(club, "Tool")
    items[0].tags.add(tag)
    r = club_admin_client.get(grid_url(club))
    assert r.status_code == 200
    assert len(r.context["rows"]) == 50
    assert r.context["page_obj"].paginator.num_pages == 2
    r = club_admin_client.get(grid_url(club, f"?tag={tag.pk}"))
    assert [row["item"].pk for row in r.context["rows"]] == [items[0].pk]
    r = club_admin_client.get(grid_url(club, "?q=Thing 007"))
    assert [row["item"].pk for row in r.context["rows"]] == [items[6].pk]


@pytest.mark.story("U597")
def test_header_link_and_datalist(club, club_admin_client):
    make_item_tag(club, "Active")
    make_item_tag(club, "Gone", retired=True)
    r = club_admin_client.get(reverse("items:index", args=[club.slug]) + "?q=x")
    link = [x for x in r.context["sheet_links"] if x["label"] == "Edit as grid"][0]
    assert link["url"].endswith("/sheet/grid/?q=x")
    html = club_admin_client.get(grid_url(club)).content.decode()
    datalist = re.search(r'<datalist id="grid-tags">(.*?)</datalist>', html, re.S).group(1)
    assert "active" in datalist
    assert "gone" not in datalist


@pytest.mark.story("U597")
def test_bundle_text(club, club_admin_client):
    Item.objects.create(
        club=club, name="Arrows", value_cp=100, value_units=20, is_stacked=True, unit_name="arrow"
    )
    assert "per 20 arrows" in club_admin_client.get(grid_url(club)).content.decode()


@pytest.mark.story("U597")
def test_save_changes_rows_and_skips_unchanged(club, club_admin_client):
    items = make_items(club, 4)
    tag = make_item_tag(club, "Tool")
    r = club_admin_client.get(grid_url(club))
    data = post_data(r)
    for item in items[:3]:
        data[f"{item.pk}-value"] = "12.50"
        data[f"{item.pk}-weight"] = "2"
        data[f"{item.pk}-rarity"] = "rare"
        data[f"{item.pk}-tags"] = "Tool"
    r = club_admin_client.post(grid_url(club, "?q=Thing"), data)
    assert r.status_code == 302
    assert r.url == grid_url(club, "?q=Thing")
    page = club_admin_client.get(r.url)
    assert "Saved 3 items." in page.content.decode()
    for item in items[:3]:
        item.refresh_from_db()
        assert (item.value_cp, item.weight_hundredth_lb, item.rarity) == (1250, 200, "rare")
        assert list(item.tags.all()) == [tag]
    items[3].refresh_from_db()
    assert items[3].value_cp == 400


@pytest.mark.story("U598")
def test_bad_cell_saves_nothing(club, club_admin_client):
    a, b = make_items(club, 2)
    data = post_data(club_admin_client.get(grid_url(club)))
    data[f"{a.pk}-value"] = "9"
    data[f"{b.pk}-value"] = "abc"
    r = club_admin_client.post(grid_url(club), data)
    assert r.status_code == 200
    html = r.content.decode()
    assert 'aria-invalid="true"' in html
    assert f'aria-describedby="cell-{b.pk}-value-error"' in html
    assert f'href="#cell-{b.pk}-value"' in html
    assert 'value="abc"' in html
    a.refresh_from_db()
    assert a.value_cp == 100


@pytest.mark.story("U598")
def test_generated_and_foreign_rows_refused(club, other_club, club_admin_client):
    (a,) = make_items(club, 1)
    (foreign,) = make_items(other_club, 1)
    base = Item.objects.create(club=club, name="Base", value_cp=100)
    from items.models import Enchantment

    ench = Enchantment.objects.create(club=club, name_pattern="{base} +1")
    gen = Item.objects.create(club=club, name="Gen", value_cp=100, base_item=base, enchantment=ench)
    data = post_data(club_admin_client.get(grid_url(club)))
    data[f"{a.pk}-value"] = "9"
    for pk, fp in ((foreign.pk, "x"), (gen.pk, "x")):
        data["row"].append(str(pk))
        data[f"{pk}-fp"] = fp
        for name in ("value", "weight", "rarity", "tags", "armor_base_ac", "armor_dex", "ac_bonus"):
            data[f"{pk}-{name}-was"] = ""
            data[f"{pk}-{name}"] = "5" if name == "value" else ""
    r = club_admin_client.post(grid_url(club), data)
    assert r.status_code == 200
    a.refresh_from_db()
    foreign.refresh_from_db()
    assert (a.value_cp, foreign.value_cp) == (100, 100)


@pytest.mark.story("U599")
def test_conflict_warns_and_second_save_overwrites(club, club_admin_client):
    (a,) = make_items(club, 1)
    data = post_data(club_admin_client.get(grid_url(club)))
    data[f"{a.pk}-value"] = "9"
    Item.objects.filter(pk=a.pk).update(value_cp=777)
    r = club_admin_client.post(grid_url(club), data)
    assert r.status_code == 200
    assert "Someone else changed this item since you opened the page." in r.content.decode()
    a.refresh_from_db()
    assert a.value_cp == 777
    again = post_data(r, **{f"{a.pk}-value": "9"})
    assert club_admin_client.post(grid_url(club), again).status_code == 302
    a.refresh_from_db()
    assert a.value_cp == 900


@pytest.mark.story("U597")
def test_permissions_and_field_count(club, game_master, player, login, club_admin_client):
    make_items(club, 50)
    for user in (game_master, player):
        assert login(user).get(grid_url(club)).status_code == 403
        assert login(user).post(grid_url(club), {}).status_code == 403
    data = post_data(club_admin_client.get(grid_url(club)))
    assert sum(len(v) if isinstance(v, list) else 1 for v in data.values()) < 1000


@pytest.mark.story("U599")
def test_second_save_keeps_untouched_cells(club, club_admin_client):
    (a,) = make_items(club, 1)
    data = post_data(club_admin_client.get(grid_url(club)))
    data[f"{a.pk}-weight"] = "3"
    Item.objects.filter(pk=a.pk).update(value_cp=12345)
    r = club_admin_client.post(grid_url(club), data)
    assert r.status_code == 200
    again = post_data(r)
    assert club_admin_client.post(grid_url(club), again).status_code == 302
    a.refresh_from_db()
    assert (a.value_cp, a.weight_hundredth_lb) == (12345, 300)


@pytest.mark.story("U731")
def test_grid_edits_armor_and_rejects_bad_cells(club, club_admin_client):
    (a,) = make_items(club, 1)
    data = post_data(club_admin_client.get(grid_url(club)))
    data[f"{a.pk}-armor_base_ac"] = "14"
    data[f"{a.pk}-armor_dex"] = "max2"
    assert club_admin_client.post(grid_url(club), data).status_code == 302
    a.refresh_from_db()
    assert (a.armor_base_ac, a.armor_dex) == (14, "max2")
    data = post_data(club_admin_client.get(grid_url(club)))
    data[f"{a.pk}-ac_bonus"] = "0"
    data[f"{a.pk}-value"] = "9"
    r = club_admin_client.post(grid_url(club), data)
    assert r.status_code == 200
    assert f"cell-{a.pk}-ac_bonus" in r.content.decode()
    a.refresh_from_db()
    assert a.ac_bonus is None
    assert a.value_cp == 100


@pytest.mark.story("U731")
def test_grid_conflict_names_armor(club, club_admin_client):
    (a,) = make_items(club, 1)
    data = post_data(club_admin_client.get(grid_url(club)))
    data[f"{a.pk}-ac_bonus"] = "1"
    Item.objects.filter(pk=a.pk).update(armor_base_ac=12, armor_dex="full")
    r = club_admin_client.post(grid_url(club), data)
    assert "base AC 12" in r.content.decode()
    a.refresh_from_db()
    assert a.ac_bonus is None
