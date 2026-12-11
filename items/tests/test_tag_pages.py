"""Tests for the item tag management pages (U204)."""

import pytest
from django.db import IntegrityError, transaction
from django.urls import reverse

from items.models import Item, ItemTag
from items.tests.factories import ItemTagFactory

pytestmark = [pytest.mark.django_db, pytest.mark.story("U204")]


# --- Helpers ---

def get(client, url, user=None, follow=True):
    if user:
        client.force_login(user)
    return client.get(url, follow=follow)


def post(client, url, data, user=None, follow=True, **extra):
    if user:
        client.force_login(user)
    return client.post(url, data, follow=follow, **extra)


def htmx_get(client, url, user=None):
    if user:
        client.force_login(user)
    return client.get(url, HTTP_HX_REQUEST="true")


def htmx_post(client, url, data, user=None, **extra):
    if user:
        client.force_login(user)
    return client.post(url, data, HTTP_HX_REQUEST="true", **extra)


# --- Create ---

def test_tag_create_get_modal(client, club_admin, club):
    url = reverse("items:tag_create", args=[club.slug])
    resp = htmx_get(client, url, club_admin)
    assert resp.status_code == 200
    assert "New tag" in resp.content.decode()
    assert "form" in resp.content.decode()


def test_tag_create_get_page(client, club_admin, club):
    url = reverse("items:tag_create", args=[club.slug])
    resp = get(client, url, club_admin)
    assert resp.status_code == 200
    assert "New tag" in resp.content.decode()


def test_tag_create_post_htmx(client, club_admin, club):
    url = reverse("items:tag_create", args=[club.slug])
    resp = htmx_post(client, url, {"name": "Sword"}, club_admin)
    assert resp.status_code == 204
    assert resp.headers.get("HX-Trigger") is not None
    assert ItemTag.objects.filter(club=club, name="Sword").exists()


def test_tag_create_post_page(client, club_admin, club):
    url = reverse("items:tag_create", args=[club.slug])
    resp = post(client, url, {"name": "Axe"}, club_admin)
    assert resp.status_code == 200  # redirect to tags list
    assert ItemTag.objects.filter(club=club, name="Axe").exists()


def test_tag_create_duplicate_name_refused(client, club_admin, club):
    ItemTag.objects.create(club=club, name="Sword")
    url = reverse("items:tag_create", args=[club.slug])
    resp = htmx_post(client, url, {"name": "sword"}, club_admin)  # different case
    assert resp.status_code == 400
    assert "already exists" in resp.content.decode()
    assert ItemTag.objects.filter(club=club).count() == 1


def test_tag_create_blank_name_refused(client, club_admin, club):
    url = reverse("items:tag_create", args=[club.slug])
    resp = htmx_post(client, url, {"name": "  "}, club_admin)
    assert resp.status_code == 400
    assert "blank" in resp.content.decode().lower()


def test_tag_create_name_too_long_refused(client, club_admin, club):
    url = reverse("items:tag_create", args=[club.slug])
    resp = htmx_post(client, url, {"name": "x" * 41}, club_admin)
    assert resp.status_code == 400
    assert "40" in resp.content.decode()


# --- Rename ---

def test_tag_rename_get_modal(client, club_admin, club):
    tag = ItemTagFactory.create(club, name="OldName")
    url = reverse("items:tag_rename", args=[club.slug, tag.pk])
    resp = htmx_get(client, url, club_admin)
    assert resp.status_code == 200
    assert "Rename OldName" in resp.content.decode()


def test_tag_rename_post_htmx(client, club_admin, club):
    tag = ItemTagFactory.create(club, name="OldName")
    url = reverse("items:tag_rename", args=[club.slug, tag.pk])
    resp = htmx_post(client, url, {"name": "NewName"}, club_admin)
    assert resp.status_code == 204
    tag.refresh_from_db()
    assert tag.name == "NewName"


def test_tag_rename_duplicate_name_refused(client, club_admin, club):
    ItemTagFactory.create(club, name="Existing")
    tag = ItemTagFactory.create(club, name="ToRename")
    url = reverse("items:tag_rename", args=[club.slug, tag.pk])
    resp = htmx_post(client, url, {"name": "existing"}, club_admin)  # different case
    assert resp.status_code == 400
    assert "already exists" in resp.content.decode()
    tag.refresh_from_db()
    assert tag.name == "ToRename"


def test_tag_rename_to_case_change_of_self_allowed(client, club_admin, club):
    """Renaming to a case-change of itself is allowed (e.g., 'Sword' -> 'sword')."""
    tag = ItemTagFactory.create(club, name="Sword")
    url = reverse("items:tag_rename", args=[club.slug, tag.pk])
    resp = htmx_post(client, url, {"name": "sword"}, club_admin)
    assert resp.status_code == 204
    tag.refresh_from_db()
    assert tag.name == "sword"


def test_tag_rename_blank_name_refused(client, club_admin, club):
    tag = ItemTagFactory.create(club, name="Valid")
    url = reverse("items:tag_rename", args=[club.slug, tag.pk])
    resp = htmx_post(client, url, {"name": "  "}, club_admin)
    assert resp.status_code == 400
    assert "blank" in resp.content.decode().lower()


def test_tag_rename_name_too_long_refused(client, club_admin, club):
    tag = ItemTagFactory.create(club, name="Valid")
    url = reverse("items:tag_rename", args=[club.slug, tag.pk])
    resp = htmx_post(client, url, {"name": "x" * 41}, club_admin)
    assert resp.status_code == 400
    assert "40" in resp.content.decode()


# --- List ---

def test_tag_list_shows_all_tags_with_counts(client, club_admin, club):
    tag1 = ItemTagFactory.create(club, name="Weapon")
    tag2 = ItemTagFactory.create(club, name="Armor")
    tag3 = ItemTagFactory.create(club, name="RetiredTag", retired=True)
    item = Item.objects.create(club=club, name="Longsword")
    item.tags.add(tag1)

    url = reverse("items:tags", args=[club.slug])
    resp = get(client, url, club_admin)
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "Weapon" in content
    assert "Armor" in content
    assert "RetiredTag" in content
    assert "Retired" in content  # badge
    assert "1" in content  # item count for Weapon


def test_tag_list_retired_tags_show_last(client, club_admin, club):
    """Retired tags should appear after active tags."""
    tag_active = ItemTagFactory.create(club, name="ActiveTag")
    tag_retired = ItemTagFactory.create(club, name="RetiredTag", retired=True)
    tag_active2 = ItemTagFactory.create(club, name="ActiveZebra")

    url = reverse("items:tags", args=[club.slug])
    resp = get(client, url, club_admin)
    content = resp.content.decode()
    # Find positions
    active_pos = content.index("ActiveTag")
    retired_pos = content.index("RetiredTag")
    active2_pos = content.index("ActiveZebra")
    # Active tags should come before retired
    assert active_pos < retired_pos
    assert active2_pos < retired_pos


def test_tag_list_only_shows_request_club_tags(client, club_admin, club, other_club):
    ItemTagFactory.create(club, name="MyTag")
    ItemTagFactory.create(other_club, name="OtherTag")

    url = reverse("items:tags", args=[club.slug])
    resp = get(client, url, club_admin)
    content = resp.content.decode()
    assert "MyTag" in content
    assert "OtherTag" not in content


# --- Retire / Restore ---

def test_tag_retire_htmx(client, club_admin, club):
    tag = ItemTagFactory.create(club, name="ToRetire")
    url = reverse("items:tag_retire", args=[club.slug, tag.pk])
    resp = htmx_post(client, url, {}, club_admin)
    assert resp.status_code == 204
    assert resp.headers.get("HX-Trigger") is not None
    tag.refresh_from_db()
    assert tag.retired is True


def test_tag_retire_page(client, club_admin, club):
    tag = ItemTagFactory.create(club, name="ToRetire")
    url = reverse("items:tag_retire", args=[club.slug, tag.pk])
    resp = post(client, url, {}, club_admin)
    assert resp.status_code == 200
    tag.refresh_from_db()
    assert tag.retired is True


def test_tag_restore_htmx(client, club_admin, club):
    tag = ItemTagFactory.create(club, name="ToRestore", retired=True)
    url = reverse("items:tag_restore", args=[club.slug, tag.pk])
    resp = htmx_post(client, url, {}, club_admin)
    assert resp.status_code == 204
    tag.refresh_from_db()
    assert tag.retired is False


def test_tag_retire_keeps_item_links(client, club_admin, club):
    """Retiring a tag keeps it on items."""
    tag = ItemTagFactory.create(club, name="Weapon")
    item = Item.objects.create(club=club, name="Longsword")
    item.tags.add(tag)

    url = reverse("items:tag_retire", args=[club.slug, tag.pk])
    htmx_post(client, url, {}, club_admin)

    tag.refresh_from_db()
    item.refresh_from_db()
    assert tag.retired is True
    assert tag in item.tags.all()


# --- Delete ---

def test_tag_delete_get_shows_confirm_with_count(client, club_admin, club):
    tag = ItemTagFactory.create(club, name="ToDelete")
    item1 = Item.objects.create(club=club, name="Item 1")
    item2 = Item.objects.create(club=club, name="Item 2")
    item1.tags.add(tag)
    item2.tags.add(tag)

    url = reverse("items:tag_delete", args=[club.slug, tag.pk])
    resp = htmx_get(client, url, club_admin)
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "2 items use this tag" in content


def test_tag_delete_get_no_items(client, club_admin, club):
    tag = ItemTagFactory.create(club, name="Unused")
    url = reverse("items:tag_delete", args=[club.slug, tag.pk])
    resp = htmx_get(client, url, club_admin)
    content = resp.content.decode()
    assert "No items use this tag" in content


def test_tag_delete_post_removes_tag_and_links(client, club_admin, club):
    tag = ItemTagFactory.create(club, name="ToDelete")
    item = Item.objects.create(club=club, name="Item")
    item.tags.add(tag)
    item_count = tag.items.count()

    url = reverse("items:tag_delete", args=[club.slug, tag.pk])
    resp = htmx_post(client, url, {}, club_admin)
    assert resp.status_code == 204
    assert not ItemTag.objects.filter(pk=tag.pk).exists()
    # Item still exists but tag link is gone
    item.refresh_from_db()
    assert item.tags.count() == 0


def test_tag_delete_flash_message(client, club_admin, club):
    tag = ItemTagFactory.create(club, name="ToDelete")
    item = Item.objects.create(club=club, name="Item")
    item.tags.add(tag)

    url = reverse("items:tag_delete", args=[club.slug, tag.pk])
    resp = post(client, url, {}, club_admin)
    # Check for success message in session
    messages = list(resp.wsgi_request._messages)
    assert len(messages) == 1
    assert "Deleted ToDelete" in str(messages[0])
    assert "1 items" in str(messages[0])


# --- Non-admin access ---

VIEWS_NEEDING_PK = {
    "items:tag_rename",
    "items:tag_retire",
    "items:tag_restore",
    "items:tag_delete",
}

@pytest.mark.parametrize("view_name", [
    "items:tags",
    "items:tag_create",
    "items:tag_rename",
    "items:tag_retire",
    "items:tag_restore",
    "items:tag_delete",
])
def test_non_admin_player_get_403(client, player, club, view_name):
    args = [club.slug]
    if view_name in VIEWS_NEEDING_PK:
        args.append(1)
    url = reverse(view_name, args=args)
    resp = get(client, url, player, follow=False)
    assert resp.status_code == 403


@pytest.mark.parametrize("view_name", [
    "items:tags",
    "items:tag_create",
    "items:tag_rename",
    "items:tag_retire",
    "items:tag_restore",
    "items:tag_delete",
])
def test_non_admin_gm_get_403(client, game_master, club, view_name):
    args = [club.slug]
    if view_name in VIEWS_NEEDING_PK:
        args.append(1)
    url = reverse(view_name, args=args)
    resp = get(client, url, game_master, follow=False)
    assert resp.status_code == 403


def test_anonymous_redirected_to_login(client, club):
    url = reverse("items:tags", args=[club.slug])
    resp = get(client, url, None, follow=False)
    assert resp.status_code == 302
    assert "/accounts/login/" in resp.url


# --- Cross-club access ---

@pytest.mark.parametrize("view_name", [
    "items:tag_rename",
    "items:tag_retire",
    "items:tag_restore",
    "items:tag_delete",
])
def test_other_club_tag_returns_404(client, club_admin, club, other_club, view_name):
    tag = ItemTagFactory.create(other_club, name="OtherClubTag")
    url = reverse(view_name, args=[club.slug, tag.pk])
    # tag_retire and tag_restore are POST-only
    if view_name in {"items:tag_retire", "items:tag_restore"}:
        resp = post(client, url, {}, club_admin, follow=False)
    else:
        resp = get(client, url, club_admin, follow=False)
    assert resp.status_code == 404


# --- Nav link ---

def test_nav_link_visible_to_admin(client, club_admin, club):
    url = reverse("club_home", args=[club.slug])
    resp = get(client, url, club_admin)
    assert 'href="' + reverse("items:tags", args=[club.slug]) + '"' in resp.content.decode()


def test_nav_link_absent_for_player(client, player, club):
    url = reverse("club_home", args=[club.slug])
    resp = get(client, url, player)
    assert 'href="' + reverse("items:tags", args=[club.slug]) + '"' not in resp.content.decode()


def test_nav_link_absent_for_gm(client, game_master, club):
    url = reverse("club_home", args=[club.slug])
    resp = get(client, url, game_master)
    assert 'href="' + reverse("items:tags", args=[club.slug]) + '"' not in resp.content.decode()


def test_nav_search_markup_present(client, club_admin, club):
    url = reverse("club_home", args=[club.slug])
    resp = get(client, url, club_admin)
    content = resp.content.decode()
    assert 'id="site-menu-search"' in content
    assert 'wm-menu-link' in content


# --- Django Admin ---

def test_admin_itemtag_changelist_loads(admin_client, club):
    url = reverse("admin:items_itemtag_changelist")
    resp = admin_client.get(url)
    assert resp.status_code == 200


def test_admin_item_change_shows_tags_field(admin_client, club):
    item = Item.objects.create(club=club, name="Test Item")
    url = reverse("admin:items_item_change", args=[item.pk])
    resp = admin_client.get(url)
    assert resp.status_code == 200
    assert "tags" in resp.content.decode()


def test_admin_itemtag_choices_limited_to_items_club(admin_client, club, other_club):
    """The tags M2M widget should only show tags from the item's club."""
    tag1 = ItemTagFactory.create(club, name="MyTag")
    tag2 = ItemTagFactory.create(other_club, name="OtherTag")
    item = Item.objects.create(club=club, name="Test Item")

    url = reverse("admin:items_item_change", args=[item.pk])
    resp = admin_client.get(url)
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "MyTag" in content
    assert "OtherTag" not in content


# --- Race condition ---

def test_tag_create_race_condition(client, club_admin, club):
    """Simulate race: two concurrent creates of same name."""
    url = reverse("items:tag_create", args=[club.slug])
    # First request succeeds
    resp1 = htmx_post(client, url, {"name": "RaceTag"}, club_admin)
    assert resp1.status_code == 204
    # Second request should get form error, not 500
    resp2 = htmx_post(client, url, {"name": "RaceTag"}, club_admin)
    assert resp2.status_code == 400
    assert "already exists" in resp2.content.decode()
    assert ItemTag.objects.filter(club=club, name="RaceTag").count() == 1