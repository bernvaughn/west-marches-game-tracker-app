"""Tests for admin delete safety: Club, Character, Item cannot be deleted when they have history."""

import pytest
from django.urls import reverse

from accounts.models import Club
from items.models import Item
from ledger.services import Line, record
from player_characters.models import Character, CharacterStatusChange


def _has_main_delete_link(content: str) -> bool:
    """Check if the main object delete link is present in the change form.

    This looks for the delete link in the submit-row, not the related
    widget wrapper delete links for foreign key fields.
    """
    # The main delete link is in the submit-row and points to the delete URL
    # Pattern: <a href=".../delete/" class="deletelink">Delete</a>
    # or in submit-row div
    import re

    # Look for delete link in submit-row context
    submit_row_match = re.search(r'<div class="submit-row">(.*?)</div>', content, re.DOTALL)
    if submit_row_match:
        submit_row = submit_row_match.group(1)
        # Check for delete link with href ending in /delete/
        if re.search(r'href="[^"]*/delete/"', submit_row):
            return True
    return False


# --- Club tests ---


@pytest.mark.django_db
class TestClubAdminDeleteSafety:
    def test_changelist_loads(self, login, site_admin, club):
        """Club changelist loads and shows the row."""
        client = login(site_admin)
        response = client.get(reverse("admin:accounts_club_changelist"))
        assert response.status_code == 200
        assert club.name.encode() in response.content

    def test_change_form_protected_with_character(self, login, site_admin, club, character):
        """Club with a character shows delete block message, no delete link."""
        client = login(site_admin)
        response = client.get(reverse("admin:accounts_club_change", args=[club.pk]))
        assert response.status_code == 200
        content = response.content.decode()
        assert (
            "Delete is off: This club has characters or ledger entries,"
            " so it cannot be deleted." in content
        )
        assert not _has_main_delete_link(content)

    def test_change_form_protected_with_ledger(self, login, site_admin, club, character, item):
        """Club with a ledger entry shows delete block message, no delete link."""
        client = login(site_admin)
        record(character, "award", [Line(item=item, quantity=1)])
        club.refresh_from_db()
        response = client.get(reverse("admin:accounts_club_change", args=[club.pk]))
        assert response.status_code == 200
        content = response.content.decode()
        assert (
            "Delete is off: This club has characters or ledger entries,"
            " so it cannot be deleted." in content
        )
        assert not _has_main_delete_link(content)

    def test_change_form_free(self, login, site_admin):
        """Empty club (no characters, no ledger) shows delete link, no block message."""
        client = login(site_admin)
        free_club = Club.objects.create(name="Free Club", slug="free-club")
        response = client.get(reverse("admin:accounts_club_change", args=[free_club.pk]))
        assert response.status_code == 200
        content = response.content.decode()
        assert _has_main_delete_link(content)
        assert "Delete is off" not in content

    def test_delete_url_protected_with_character(self, login, site_admin, club, character):
        """Delete URL returns 403 when club has a character."""
        client = login(site_admin)
        response = client.get(reverse("admin:accounts_club_delete", args=[club.pk]))
        assert response.status_code == 403

    def test_delete_url_protected_with_ledger(self, login, site_admin, club, character, item):
        """Delete URL returns 403 when club has a ledger entry."""
        client = login(site_admin)
        record(character, "award", [Line(item=item, quantity=1)])
        club.refresh_from_db()
        response = client.get(reverse("admin:accounts_club_delete", args=[club.pk]))
        assert response.status_code == 403

    def test_delete_url_free(self, login, site_admin):
        """Delete URL returns 200 for empty club."""
        client = login(site_admin)
        free_club = Club.objects.create(name="Free Club", slug="free-club")
        response = client.get(reverse("admin:accounts_club_delete", args=[free_club.pk]))
        assert response.status_code == 200

    def test_bulk_delete_protected_with_character(self, login, site_admin, club, character):
        """Bulk delete does not delete a club with a character."""
        client = login(site_admin)
        response = client.post(
            reverse("admin:accounts_club_changelist"),
            {
                "action": "delete_selected",
                "_selected_action": [club.pk],
                "post": "yes",
            },
        )
        assert response.status_code in (200, 302)
        assert Club.objects.filter(pk=club.pk).exists()

    def test_bulk_delete_protected_with_ledger(self, login, site_admin, club, character, item):
        """Bulk delete does not delete a club with a ledger entry."""
        client = login(site_admin)
        record(character, "award", [Line(item=item, quantity=1)])
        club.refresh_from_db()
        response = client.post(
            reverse("admin:accounts_club_changelist"),
            {
                "action": "delete_selected",
                "_selected_action": [club.pk],
                "post": "yes",
            },
        )
        assert response.status_code in (200, 302)
        assert Club.objects.filter(pk=club.pk).exists()

    def test_bulk_delete_free(self, login, site_admin):
        """Bulk delete removes an empty club."""
        client = login(site_admin)
        free_club = Club.objects.create(name="Free Club", slug="free-club")
        response = client.post(
            reverse("admin:accounts_club_changelist"),
            {
                "action": "delete_selected",
                "_selected_action": [free_club.pk],
                "post": "yes",
            },
        )
        assert response.status_code in (200, 302)
        assert not Club.objects.filter(pk=free_club.pk).exists()

    def test_has_delete_permission_none_returns_true(self, site_admin):
        """has_delete_permission(request, None) returns True for superuser."""
        from django.contrib.admin import site

        from accounts.admin import ClubAdmin

        admin = ClubAdmin(Club, site)
        request = type("Request", (), {"user": site_admin})()
        assert admin.has_delete_permission(request, None) is True


# --- Character tests ---


@pytest.mark.django_db
class TestCharacterAdminDeleteSafety:
    def test_changelist_loads(self, login, site_admin, character):
        """Character changelist loads and shows the row."""
        client = login(site_admin)
        response = client.get(reverse("admin:player_characters_character_changelist"))
        assert response.status_code == 200
        assert character.name.encode() in response.content

    def test_change_form_protected_with_ledger(self, login, site_admin, character, item):
        """Character with ledger entry shows delete block message, no delete link."""
        client = login(site_admin)
        record(character, "award", [Line(item=item, quantity=1)])
        response = client.get(
            reverse("admin:player_characters_character_change", args=[character.pk])
        )
        assert response.status_code == 200
        content = response.content.decode()
        assert (
            "Delete is off: This character has ledger entries or status changes,"
            " so it cannot be deleted." in content
        )
        assert not _has_main_delete_link(content)

    def test_change_form_protected_with_status_change(self, login, site_admin, character):
        """Character with status change shows delete block message, no delete link."""
        client = login(site_admin)
        CharacterStatusChange.objects.create(character=character, kind="died")
        response = client.get(
            reverse("admin:player_characters_character_change", args=[character.pk])
        )
        assert response.status_code == 200
        content = response.content.decode()
        assert (
            "Delete is off: This character has ledger entries or status changes,"
            " so it cannot be deleted." in content
        )
        assert not _has_main_delete_link(content)

    def test_change_form_free(self, login, site_admin, club, player):
        """Character with no history shows delete link, no block message."""
        client = login(site_admin)
        owner = player.memberships.get(club=club)
        free_character = Character.objects.create(club=club, owner=owner, name="Free Char")
        response = client.get(
            reverse("admin:player_characters_character_change", args=[free_character.pk])
        )
        assert response.status_code == 200
        content = response.content.decode()
        assert _has_main_delete_link(content)
        assert "Delete is off" not in content

    def test_delete_url_protected_with_ledger(self, login, site_admin, character, item):
        """Delete URL returns 403 when character has a ledger entry."""
        client = login(site_admin)
        record(character, "award", [Line(item=item, quantity=1)])
        response = client.get(
            reverse("admin:player_characters_character_delete", args=[character.pk])
        )
        assert response.status_code == 403

    def test_delete_url_protected_with_status_change(self, login, site_admin, character):
        """Delete URL returns 403 when character has a status change."""
        client = login(site_admin)
        CharacterStatusChange.objects.create(character=character, kind="died")
        response = client.get(
            reverse("admin:player_characters_character_delete", args=[character.pk])
        )
        assert response.status_code == 403

    def test_delete_url_free(self, login, site_admin, club, player):
        """Delete URL returns 200 for character with no history."""
        client = login(site_admin)
        owner = player.memberships.get(club=club)
        free_character = Character.objects.create(club=club, owner=owner, name="Free Char")
        response = client.get(
            reverse("admin:player_characters_character_delete", args=[free_character.pk])
        )
        assert response.status_code == 200

    def test_bulk_delete_protected_with_ledger(self, login, site_admin, character, item):
        """Bulk delete does not delete a character with a ledger entry."""
        client = login(site_admin)
        record(character, "award", [Line(item=item, quantity=1)])
        response = client.post(
            reverse("admin:player_characters_character_changelist"),
            {
                "action": "delete_selected",
                "_selected_action": [character.pk],
                "post": "yes",
            },
        )
        assert response.status_code in (200, 302)
        assert Character.objects.filter(pk=character.pk).exists()

    def test_bulk_delete_protected_with_status_change(self, login, site_admin, character):
        """Bulk delete does not delete a character with a status change."""
        client = login(site_admin)
        CharacterStatusChange.objects.create(character=character, kind="died")
        response = client.post(
            reverse("admin:player_characters_character_changelist"),
            {
                "action": "delete_selected",
                "_selected_action": [character.pk],
                "post": "yes",
            },
        )
        assert response.status_code in (200, 302)
        assert Character.objects.filter(pk=character.pk).exists()

    def test_bulk_delete_free(self, login, site_admin, club, player):
        """Bulk delete removes a character with no history."""
        client = login(site_admin)
        owner = player.memberships.get(club=club)
        free_character = Character.objects.create(club=club, owner=owner, name="Free Char")
        response = client.post(
            reverse("admin:player_characters_character_changelist"),
            {
                "action": "delete_selected",
                "_selected_action": [free_character.pk],
                "post": "yes",
            },
        )
        assert response.status_code in (200, 302)
        assert not Character.objects.filter(pk=free_character.pk).exists()

    def test_has_delete_permission_none_returns_true(self, site_admin):
        """has_delete_permission(request, None) returns True for superuser."""
        from django.contrib.admin import site

        from player_characters.admin import CharacterAdmin

        admin = CharacterAdmin(Character, site)
        request = type("Request", (), {"user": site_admin})()
        assert admin.has_delete_permission(request, None) is True


# --- Item tests ---


@pytest.mark.django_db
class TestItemAdminDeleteSafety:
    def test_changelist_loads(self, login, site_admin, item):
        """Item changelist loads and shows the row."""
        client = login(site_admin)
        response = client.get(reverse("admin:items_item_changelist"))
        assert response.status_code == 200
        assert item.name.encode() in response.content

    def test_change_form_protected_with_ledger_line(self, login, site_admin, character, item):
        """Item used in a ledger line shows delete block message, no delete link."""
        client = login(site_admin)
        record(character, "award", [Line(item=item, quantity=1)])
        response = client.get(reverse("admin:items_item_change", args=[item.pk]))
        assert response.status_code == 200
        content = response.content.decode()
        assert (
            "Delete is off: This item is used by ledger lines, so it cannot be deleted." in content
        )
        assert not _has_main_delete_link(content)

    def test_change_form_free(self, login, site_admin, club):
        """Item with no ledger lines shows delete link, no block message."""
        client = login(site_admin)
        free_item = Item.objects.create(club=club, name="Free Item", value_cp=100)
        response = client.get(reverse("admin:items_item_change", args=[free_item.pk]))
        assert response.status_code == 200
        content = response.content.decode()
        assert _has_main_delete_link(content)
        assert "Delete is off" not in content

    def test_delete_url_protected_with_ledger_line(self, login, site_admin, character, item):
        """Delete URL returns 403 when item has a ledger line."""
        client = login(site_admin)
        record(character, "award", [Line(item=item, quantity=1)])
        response = client.get(reverse("admin:items_item_delete", args=[item.pk]))
        assert response.status_code == 403

    def test_delete_url_free(self, login, site_admin, club):
        """Delete URL returns 200 for item with no ledger lines."""
        client = login(site_admin)
        free_item = Item.objects.create(club=club, name="Free Item", value_cp=100)
        response = client.get(reverse("admin:items_item_delete", args=[free_item.pk]))
        assert response.status_code == 200

    def test_bulk_delete_protected_with_ledger_line(self, login, site_admin, character, item):
        """Bulk delete does not delete an item with a ledger line."""
        client = login(site_admin)
        record(character, "award", [Line(item=item, quantity=1)])
        response = client.post(
            reverse("admin:items_item_changelist"),
            {
                "action": "delete_selected",
                "_selected_action": [item.pk],
                "post": "yes",
            },
        )
        assert response.status_code in (200, 302)
        assert Item.objects.filter(pk=item.pk).exists()

    def test_bulk_delete_free(self, login, site_admin, club):
        """Bulk delete removes an item with no ledger lines."""
        client = login(site_admin)
        free_item = Item.objects.create(club=club, name="Free Item", value_cp=100)
        response = client.post(
            reverse("admin:items_item_changelist"),
            {
                "action": "delete_selected",
                "_selected_action": [free_item.pk],
                "post": "yes",
            },
        )
        assert response.status_code in (200, 302)
        assert not Item.objects.filter(pk=free_item.pk).exists()

    def test_has_delete_permission_none_returns_true(self, site_admin):
        """has_delete_permission(request, None) returns True for superuser."""
        from django.contrib.admin import site

        from items.admin import ItemAdmin

        admin = ItemAdmin(Item, site)
        request = type("Request", (), {"user": site_admin})()
        assert admin.has_delete_permission(request, None) is True
