import re

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from items.models import Item
from items.tests.factories import ItemTagFactory

pytestmark = [pytest.mark.story("U205"), pytest.mark.django_db]

VALUE = {"value_pp": "", "value_gp": "", "value_sp": "", "value_cp": ""}


def url(name, club, *args):
    return reverse(f"items:{name}", args=[club.slug, *args])


def data(club, **kw):
    base = {
        "name": "Lantern",
        "description": "",
        "traits": "",
        "details": "",
        **VALUE,
    }
    base.update(kw)
    return base


def test_create_with_tags(login, club_admin, club):
    tag_a = ItemTagFactory.create(club, name="Alpha")
    tag_b = ItemTagFactory.create(club, name="Beta")
    c = login(club_admin)
    assert c.post(url("create", club), data(club, tags=[tag_a.pk, tag_b.pk])).status_code == 302
    lantern = Item.objects.get(club=club, name="Lantern")
    assert set(lantern.tags.values_list("pk", flat=True)) == {tag_a.pk, tag_b.pk}


def test_edit_adds_and_removes_tags(login, club_admin, club):
    tag_a = ItemTagFactory.create(club, name="Alpha")
    tag_b = ItemTagFactory.create(club, name="Beta")
    tag_c = ItemTagFactory.create(club, name="Gamma")
    c = login(club_admin)
    c.post(url("create", club), data(club, tags=[tag_a.pk, tag_b.pk]))
    lantern = Item.objects.get(club=club, name="Lantern")
    assert (
        c.post(url("edit", club, lantern.pk), data(club, tags=[tag_a.pk, tag_c.pk])).status_code
        == 302
    )
    lantern.refresh_from_db()
    assert set(lantern.tags.values_list("pk", flat=True)) == {tag_a.pk, tag_c.pk}


def test_many_tags_on_one_item(login, club_admin, club):
    tags = [ItemTagFactory.create(club, name=f"tag-{i}") for i in range(12)]
    c = login(club_admin)
    assert c.post(url("create", club), data(club, tags=[t.pk for t in tags])).status_code == 302
    lantern = Item.objects.get(club=club, name="Lantern")
    assert lantern.tags.count() == 12


def test_foreign_club_tag_refused_on_create(login, club_admin, club, other_club):
    foreign_tag = ItemTagFactory.create(other_club, name="Foreign")
    c = login(club_admin)
    r = c.post(url("create", club), data(club, tags=[foreign_tag.pk]))
    assert r.status_code == 200
    assert "Select a valid choice" in r.content.decode()
    assert not Item.objects.filter(name="Lantern").exists()


def test_foreign_club_tag_refused_on_edit(login, club_admin, club, other_club):
    tag_a = ItemTagFactory.create(club, name="Alpha")
    foreign_tag = ItemTagFactory.create(other_club, name="Foreign")
    c = login(club_admin)
    c.post(url("create", club), data(club, tags=[tag_a.pk]))
    lantern = Item.objects.get(club=club, name="Lantern")
    r = c.post(url("edit", club, lantern.pk), data(club, tags=[foreign_tag.pk]))
    assert r.status_code == 200
    assert "Select a valid choice" in r.content.decode()
    lantern.refresh_from_db()
    assert set(lantern.tags.values_list("pk", flat=True)) == {tag_a.pk}


def test_tags_show_on_detail_and_modal_sorted(login, club_admin, club):
    apple = ItemTagFactory.create(club, name="apple")
    banana = ItemTagFactory.create(club, name="banana")
    cherry = ItemTagFactory.create(club, name="cherry")
    c = login(club_admin)
    c.post(url("create", club), data(club, tags=[banana.pk, apple.pk, cherry.pk]))
    lantern = Item.objects.get(club=club, name="Lantern")

    detail = c.get(url("detail", club, lantern.pk)).content.decode()
    modal = c.get(url("details_modal", club, lantern.pk)).content.decode()
    for body in (detail, modal):
        assert "<dt>Tags</dt>" in body
        positions = [body.index(f">{name}<") for name in ("apple", "banana", "cherry")]
        assert positions == sorted(positions), f"tags not sorted: {body}"


def test_no_tags_shows_nothing(login, club_admin, club):
    c = login(club_admin)
    c.post(url("create", club), data(club))
    lantern = Item.objects.get(club=club, name="Lantern")
    detail = c.get(url("detail", club, lantern.pk)).content.decode()
    assert "<dt>Tags</dt>" not in detail


def test_retired_tag_kept_on_save(login, club_admin, club):
    tag = ItemTagFactory.create(club, name="old")
    c = login(club_admin)
    c.post(url("create", club), data(club, tags=[tag.pk]))
    lantern = Item.objects.get(club=club, name="Lantern")
    assert lantern.tags.filter(pk=tag.pk).exists()
    # Retire the tag, then re-save the item without touching tags: it must stay.
    tag.retired = True
    tag.save()
    # Re-save with the retired tag still checked: it must stay.
    assert c.post(url("edit", club, lantern.pk), data(club, tags=[tag.pk])).status_code == 302
    lantern.refresh_from_db()
    assert lantern.tags.filter(pk=tag.pk).exists()


def test_retired_tag_shown_checked_in_edit_form(login, club_admin, club):
    tag = ItemTagFactory.create(club, name="old")
    c = login(club_admin)
    c.post(url("create", club), data(club, tags=[tag.pk]))
    lantern = Item.objects.get(club=club, name="Lantern")
    tag.retired = True
    tag.save()
    body = c.get(url("edit", club, lantern.pk)).content.decode()
    match = re.search(rf'<input[^>]*name="tags"[^>]*value="{tag.pk}"[^>]*>', body)
    assert match is not None and "checked" in match.group(0), body


def test_retired_tag_not_on_item_is_refused(login, club_admin, club):
    kept = ItemTagFactory.create(club, name="Kept")
    retired = ItemTagFactory.create(club, name="old", retired=True)
    c = login(club_admin)
    c.post(url("create", club), data(club, tags=[kept.pk]))
    lantern = Item.objects.get(club=club, name="Lantern")
    r = c.post(url("edit", club, lantern.pk), data(club, tags=[retired.pk]))
    assert r.status_code == 200
    assert "Select a valid choice" in r.content.decode()
    lantern.refresh_from_db()
    assert set(lantern.tags.values_list("pk", flat=True)) == {kept.pk}


def test_retired_tag_still_shows_on_detail(login, club_admin, club):
    tag = ItemTagFactory.create(club, name="old")
    c = login(club_admin)
    c.post(url("create", club), data(club, tags=[tag.pk]))
    lantern = Item.objects.get(club=club, name="Lantern")
    tag.retired = True
    tag.save()
    body = c.get(url("detail", club, lantern.pk)).content.decode()
    assert "<dt>Tags</dt>" in body and "old" in body


def test_form_offers_only_club_active_tags(login, club_admin, club, other_club):
    active = ItemTagFactory.create(club, name="Active")
    ItemTagFactory.create(club, name="Retired", retired=True)
    foreign = ItemTagFactory.create(other_club, name="Foreign")
    c = login(club_admin)
    body = c.get(url("create", club)).content.decode()
    assert f'name="tags" value="{active.pk}"' in body
    assert f'name="tags" value="{foreign.pk}"' not in body


def test_detail_query_count_does_not_grow_per_tag(login, player, club):
    item = Item.objects.create(club=club, name="Sword")
    tags = [ItemTagFactory.create(club, name=f"t{i}") for i in range(12)]
    item.tags.set(tags)
    c = login(player)
    # Warm up one-time setup (site settings, etc.) so it isn't counted.
    c.get(url("detail", club, item.pk))
    with CaptureQueriesContext(connection) as ctx:
        c.get(url("detail", club, item.pk))
    tag_queries = [q for q in ctx if "items_itemtag" in q["sql"]]
    # Fetching the item's tags is a single M2M query, no matter how many tags.
    assert len(tag_queries) == 1


def test_unsaved_item_details_body_shows_no_tags(login, club_admin, club):
    from django.template.loader import render_to_string

    item = Item(club=club, name="Unsaved")
    body = render_to_string(
        "items/_details_body.html",
        {"item": item, "weight_precision": 1},
    )
    assert "<dt>Tags</dt>" not in body


@pytest.mark.story("U653")
def test_tags_list_has_chip_class(login, club_admin, club):
    ItemTagFactory.create(club, name="Alpha")
    ItemTagFactory.create(club, name="Beta")
    c = login(club_admin)
    page = c.get(url("create", club)).content.decode()
    pattern = (
        r'<div[^>]*id="id_tags"[^>]*class="wm-check-list--chips"'
        r'|<div[^>]*class="wm-check-list--chips"[^>]*id="id_tags"'
    )
    assert re.search(pattern, page)
    assert "js/tag_chips.js" in page
    modal = c.get(url("create", club), HTTP_HX_REQUEST="true").content.decode()
    assert "wm-check-list--chips" in modal
    assert "js/tag_chips.js" in modal


@pytest.mark.story("U653")
def test_saving_with_chips_keeps_tags(login, club_admin, club):
    tags = [ItemTagFactory.create(club, name=f"chip-{i:02d}") for i in range(13)]
    picked = [tags[0], tags[5], tags[12]]
    c = login(club_admin)
    assert c.post(url("create", club), data(club, tags=[t.pk for t in picked])).status_code == 302
    lantern = Item.objects.get(club=club, name="Lantern")
    assert set(lantern.tags.values_list("pk", flat=True)) == {t.pk for t in picked}
    page = c.get(url("edit", club, lantern.pk)).content.decode()
    checked = re.findall(r'<input[^>]*name="tags"[^>]*value="(\d+)"[^>]*checked', page)
    assert {int(v) for v in checked} == {t.pk for t in picked}
