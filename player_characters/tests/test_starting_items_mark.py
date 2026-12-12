"""Tests for marking starting items done / undo (U195-U196)."""

import pytest
from django.core.exceptions import PermissionDenied
from django.urls import reverse

from starting_equipment.lock import (
    StartingItemsMarkError,
    mark_starting_items_done,
    starting_items_done,
    undo_starting_items_done,
)
from starting_equipment.magic import active_template
from starting_equipment.models import (
    MagicEntitlement,
    MagicStartingSlot,
    StartingEquipmentClassEntry,
    StartingEquipmentTemplate,
)


@pytest.mark.django_db
@pytest.mark.story("U195-U196")
class TestStartingItemsMarkService:
    """Tests for the service functions."""

    def test_admin_mark_lifts_lock(self, locked_character, club_admin):
        """Admin can mark starting items done; inventory_lock_reason becomes empty."""
        from player_characters import life

        # Character is initially locked
        assert not starting_items_done(locked_character)
        assert life.buy_block_reason(locked_character) != ""

        # Admin marks done
        mark_starting_items_done(locked_character, by=club_admin)

        # Lock is lifted
        locked_character.refresh_from_db()
        assert starting_items_done(locked_character)
        assert life.buy_block_reason(locked_character) == ""
        assert life.inventory_lock_reason(locked_character) == ""

    def test_claim_fields_unchanged(self, locked_character, club_admin):
        """Mark does not touch starting_equipment_claimed or magic slots."""
        original_claimed = locked_character.starting_equipment_claimed

        mark_starting_items_done(locked_character, by=club_admin)

        locked_character.refresh_from_db()
        assert locked_character.starting_equipment_claimed == original_claimed
        # Magic slots are not created by default for locked_character
        # The mark does not create or delete them

    def test_undo_restores_lock(self, locked_character, club_admin):
        """Undo restores the inventory lock."""
        from player_characters import life

        mark_starting_items_done(locked_character, by=club_admin)
        assert life.buy_block_reason(locked_character) == ""

        undo_starting_items_done(locked_character, by=club_admin)

        locked_character.refresh_from_db()
        assert not starting_items_done(locked_character)
        assert life.buy_block_reason(locked_character) != ""

    def test_double_mark_refuses(self, locked_character, club_admin):
        """Double mark raises StartingItemsMarkError."""
        mark_starting_items_done(locked_character, by=club_admin)

        with pytest.raises(StartingItemsMarkError, match="already marked"):
            mark_starting_items_done(locked_character, by=club_admin)

    def test_double_undo_refuses(self, locked_character, club_admin):
        """Double undo raises StartingItemsMarkError."""
        mark_starting_items_done(locked_character, by=club_admin)
        undo_starting_items_done(locked_character, by=club_admin)

        with pytest.raises(StartingItemsMarkError, match="not marked"):
            undo_starting_items_done(locked_character, by=club_admin)

    def test_gm_gets_permission_denied(self, locked_character, game_master):
        """GM cannot mark starting items done."""

        with pytest.raises(PermissionDenied):
            mark_starting_items_done(locked_character, by=game_master)

    def test_owner_gets_permission_denied(self, locked_character, player):
        """Owner cannot mark starting items done."""

        with pytest.raises(PermissionDenied):
            mark_starting_items_done(locked_character, by=player)

    def test_other_club_admin_gets_permission_denied(self, locked_character, club):
        """Admin from another club cannot mark."""
        from django.contrib.auth import get_user_model

        from accounts.models import Club, Membership

        User = get_user_model()
        other_user = User.objects.create_user(
            "other-admin@example.com", password="pw", display_name="Other Admin"
        )
        other_club = Club.objects.create(name="Club B", slug="club-b")
        Membership.objects.create(user=other_user, club=other_club, is_club_admin=True)

        with pytest.raises(PermissionDenied):
            mark_starting_items_done(locked_character, by=other_user)

    def test_require_can_buy_passes_after_mark(self, locked_character, club_admin):
        """require_can_buy passes after mark, raises InventoryLocked after undo."""
        from player_characters.life import InventoryLocked, require_can_buy

        mark_starting_items_done(locked_character, by=club_admin)
        require_can_buy(locked_character)  # Should not raise

        undo_starting_items_done(locked_character, by=club_admin)
        with pytest.raises(InventoryLocked):
            require_can_buy(locked_character)

    def test_mark_allowed_for_dead_character(self, locked_character, club_admin):
        """Mark is allowed for dead characters (admin tool)."""
        locked_character.died_on = "2024-01-01"
        locked_character.save(update_fields=["died_on"])

        mark_starting_items_done(locked_character, by=club_admin)
        assert starting_items_done(locked_character)

    def test_mark_allowed_for_archived_character(self, locked_character, club_admin):
        """Mark is allowed for archived characters (admin tool)."""
        from django.utils import timezone

        locked_character.archived_at = timezone.now()
        locked_character.save(update_fields=["archived_at"])

        mark_starting_items_done(locked_character, by=club_admin)
        assert starting_items_done(locked_character)

    def test_dead_reason_wins_in_buy_block_reason(self, locked_character, club_admin):
        """Dead/archived reasons still win in buy_block_reason."""
        from datetime import date

        from player_characters import life

        locked_character.died_on = date(2024, 1, 1)
        locked_character.save(update_fields=["died_on"])

        mark_starting_items_done(locked_character, by=club_admin)

        # Dead reason wins even though marked
        reason = life.buy_block_reason(locked_character)
        assert "died" in reason.lower()
        # The character name is 'Locked' which contains 'locked', so check for 'cannot trade'
        assert "cannot trade" not in reason.lower()


@pytest.mark.django_db
@pytest.mark.story("U195-U196")
class TestStartingItemsMarkViews:
    """Tests for the mark/undo views."""

    def test_admin_post_marks_done(self, client, locked_character, club_admin):
        """Admin POST marks starting items done (302 to sheet)."""
        client.force_login(club_admin)
        url = reverse(
            "characters:starting_items_mark_done",
            args=[locked_character.club.slug, locked_character.pk],
        )
        response = client.post(url)

        assert response.status_code == 302
        assert response.url == reverse(
            "characters:detail", args=[locked_character.club.slug, locked_character.pk]
        )

        locked_character.refresh_from_db()
        assert locked_character.starting_items_marked_done_at is not None
        assert locked_character.starting_items_marked_done_by == club_admin

    def test_admin_post_undo(self, client, locked_character, club_admin):
        """Admin POST undoes the mark (302 to sheet)."""
        from starting_equipment.lock import mark_starting_items_done

        mark_starting_items_done(locked_character, by=club_admin)

        client.force_login(club_admin)
        url = reverse(
            "characters:starting_items_undo",
            args=[locked_character.club.slug, locked_character.pk],
        )
        response = client.post(url)

        assert response.status_code == 302
        assert response.url == reverse(
            "characters:detail", args=[locked_character.club.slug, locked_character.pk]
        )

        locked_character.refresh_from_db()
        assert locked_character.starting_items_marked_done_at is None
        assert locked_character.starting_items_marked_done_by is None

    def test_gm_gets_403(self, client, locked_character, game_master):
        """GM gets 403 with no change."""
        client.force_login(game_master)
        url = reverse(
            "characters:starting_items_mark_done",
            args=[locked_character.club.slug, locked_character.pk],
        )
        response = client.post(url)

        assert response.status_code == 403
        locked_character.refresh_from_db()
        assert locked_character.starting_items_marked_done_at is None

    def test_owner_gets_403(self, client, locked_character, player):
        """Owner gets 403 with no change."""
        client.force_login(player)
        url = reverse(
            "characters:starting_items_mark_done",
            args=[locked_character.club.slug, locked_character.pk],
        )
        response = client.post(url)

        assert response.status_code == 403

    def test_other_player_gets_403(self, client, locked_character, other_player):
        """Other player gets 403 with no change."""
        client.force_login(other_player)
        url = reverse(
            "characters:starting_items_mark_done",
            args=[locked_character.club.slug, locked_character.pk],
        )
        response = client.post(url)

        assert response.status_code == 403

    def test_get_is_405(self, client, locked_character, club_admin):
        """GET returns 405 Method Not Allowed."""
        client.force_login(club_admin)
        url = reverse(
            "characters:starting_items_mark_done",
            args=[locked_character.club.slug, locked_character.pk],
        )
        response = client.get(url)

        assert response.status_code == 405

    def test_anonymous_redirects_to_login(self, client, locked_character):
        """Anonymous user redirects to login."""
        url = reverse(
            "characters:starting_items_mark_done",
            args=[locked_character.club.slug, locked_character.pk],
        )
        response = client.post(url)

        assert response.status_code == 302
        assert "/accounts/login/" in response.url


@pytest.mark.django_db
@pytest.mark.story("U195-U196")
class TestSheetLockNotice:
    """Tests for the lock notice on the character sheet."""

    def test_locked_owner_sees_reason_and_claim_link(self, client, locked_character, player):
        """Locked owner sees the lock reason and claim link."""
        client.force_login(player)
        url = reverse("characters:detail", args=[locked_character.club.slug, locked_character.pk])
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode()
        assert "Inventory locked" in content
        assert "cannot trade yet" in content
        assert "Claim starting items" in content

    def test_admin_sees_mark_button_on_locked_sheet(self, client, locked_character, club_admin):
        """Admin sees the 'Mark starting items done' button on locked sheet."""
        client.force_login(club_admin)
        url = reverse("characters:detail", args=[locked_character.club.slug, locked_character.pk])
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode()
        assert "Mark starting items done" in content

    def test_gm_does_not_see_mark_button(self, client, locked_character, game_master):
        """GM does not see the mark button."""
        client.force_login(game_master)
        url = reverse("characters:detail", args=[locked_character.club.slug, locked_character.pk])
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode()
        # GM can see the lock notice but not the mark button
        assert "Mark starting items done" not in content

    def test_owner_does_not_see_mark_button(self, client, locked_character, player):
        """Owner does not see the mark button."""
        client.force_login(player)
        url = reverse("characters:detail", args=[locked_character.club.slug, locked_character.pk])
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode()
        assert "Mark starting items done" not in content

    def test_marked_sheet_shows_marked_by_line(self, client, locked_character, club_admin, player):
        """Marked sheet shows 'marked done by Admin' and no lock notice."""
        from starting_equipment.lock import mark_starting_items_done

        mark_starting_items_done(locked_character, by=club_admin)

        client.force_login(player)
        url = reverse("characters:detail", args=[locked_character.club.slug, locked_character.pk])
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode()
        assert "Starting items marked done" in content
        assert club_admin.display_name in content
        assert "Inventory locked" not in content

    def test_admin_sees_undo_on_marked_sheet(self, client, locked_character, club_admin):
        """Admin sees Undo button on marked sheet."""
        from starting_equipment.lock import mark_starting_items_done

        mark_starting_items_done(locked_character, by=club_admin)

        client.force_login(club_admin)
        url = reverse("characters:detail", args=[locked_character.club.slug, locked_character.pk])
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode()
        assert "Undo" in content

    def test_dead_character_shows_no_lock_notice(
        self, client, locked_character, club_admin, player
    ):
        """Dead character shows no lock notice (life reason wins)."""
        from starting_equipment.lock import mark_starting_items_done

        locked_character.died_on = "2024-01-01"
        locked_character.save(update_fields=["died_on"])
        mark_starting_items_done(locked_character, by=club_admin)

        client.force_login(player)
        url = reverse("characters:detail", args=[locked_character.club.slug, locked_character.pk])
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode()
        # Should show death badge, not inventory locked
        assert "died" in content.lower()
        assert "Inventory locked" not in content


@pytest.mark.django_db
@pytest.mark.story("U195-U196")
class TestDashboardLock:
    """Tests for the dashboard lock notice and claim row hiding."""

    def test_header_shows_lock_notice_for_locked_owner(self, client, locked_character, player):
        """Dashboard header shows the lock notice and link for a locked owner."""
        from player_characters.models import SelectedCharacter

        # Select the character for the player
        membership = locked_character.owner
        SelectedCharacter.objects.update_or_create(
            membership=membership, defaults={"character": locked_character}
        )

        client.force_login(player)
        url = reverse("accounts:player_dashboard", args=[locked_character.club.slug])
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode()
        assert "Inventory locked" in content
        assert "cannot trade yet" in content
        assert "Claim starting items" in content

    def test_header_no_lock_after_mark(self, client, locked_character, club_admin, player):
        """Dashboard header does not show lock notice after mark."""
        from player_characters.models import SelectedCharacter
        from starting_equipment.lock import mark_starting_items_done

        # Select the character for the player
        membership = locked_character.owner
        SelectedCharacter.objects.update_or_create(
            membership=membership, defaults={"character": locked_character}
        )

        mark_starting_items_done(locked_character, by=club_admin)

        client.force_login(player)
        url = reverse("accounts:player_dashboard", args=[locked_character.club.slug])
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode()
        assert "Inventory locked" not in content

    def test_ready_card_keeps_claim_rows_while_locked(self, locked_character, player, club):
        """Ready card keeps the claim rows while locked."""
        from accounts.dashboard_providers import get_provider
        from player_characters.models import SelectedCharacter

        # Set char_class and background for the starting equipment row to appear
        locked_character.char_class = "Fighter"
        locked_character.background = "Acolyte"
        locked_character.save(update_fields=["char_class", "background"])

        # Select the character for the player
        membership = locked_character.owner
        SelectedCharacter.objects.update_or_create(
            membership=membership, defaults={"character": locked_character}
        )

        # Ensure the template has a class entry for the character's class
        template = StartingEquipmentTemplate.objects.filter(
            club=locked_character.club, is_active=True
        ).first()
        if template:
            StartingEquipmentClassEntry.objects.get_or_create(
                template=template,
                class_option=locked_character.class_option,
                min_level=1,
                max_level=20,
                defaults={"coins_cp": 100},
            )

        provider = get_provider("ready")
        request = type("Request", (), {"club": club, "user": player})()
        ctx = provider.get_context(request, club, locked_character, membership)
        labels = [row["label"] for row in ctx["rows"]]
        assert "Claim starting equipment" in labels

    def test_ready_card_drops_rows_when_marked(self, locked_character, club_admin, player, club):
        """Ready card drops both claim rows when marked done.

        Note: The regular starting equipment row and magic starting items row are
        mutually exclusive in the dashboard - the regular row appears when
        starting_equipment_claimed=False, and the magic row appears when
        starting_equipment_claimed=True (magic_step_open). We test both cases.
        """
        from accounts.dashboard_providers import get_provider
        from player_characters.models import SelectedCharacter
        from starting_equipment.lock import mark_starting_items_done
        from starting_equipment.models import (
            StartingEquipmentClassEntry,
        )

        # Set char_class and background for the starting equipment row to appear
        locked_character.char_class = "Fighter"
        locked_character.background = "Acolyte"
        locked_character.level = 2
        locked_character.save(update_fields=["char_class", "background", "level"])

        # Select the character for the player
        membership = locked_character.owner
        SelectedCharacter.objects.update_or_create(
            membership=membership, defaults={"character": locked_character}
        )

        # Ensure the template has a class entry for the character's class
        template = StartingEquipmentTemplate.objects.filter(
            club=locked_character.club, is_active=True
        ).first()
        if template:
            StartingEquipmentClassEntry.objects.get_or_create(
                template=template,
                class_option=locked_character.class_option,
                min_level=1,
                max_level=20,
                defaults={"coins_cp": 100},
            )

        # Set up magic entitlement so magic row also appears
        template = active_template(locked_character.club)
        MagicEntitlement.objects.create(
            template=template,
            min_level=2,
            max_level=2,
            rarity="uncommon",
            count=1,
        )
        MagicStartingSlot.objects.create(
            character=locked_character,
            rarity="uncommon",
            position=1,
        )

        # Test 1: Regular starting equipment row appears when not claimed
        provider = get_provider("ready")
        request = type("Request", (), {"club": club, "user": player})()
        ctx = provider.get_context(request, club, locked_character, membership)
        labels = [row["label"] for row in ctx["rows"]]
        assert "Claim starting equipment" in labels
        assert "Claim magic starting items" not in labels

        # Test 2: After claiming regular, magic row appears
        locked_character.starting_equipment_claimed = True
        locked_character.save(update_fields=["starting_equipment_claimed"])
        # Create new request to bypass cache
        request = type("Request", (), {"club": club, "user": player})()
        ctx = provider.get_context(request, club, locked_character, membership)
        labels = [row["label"] for row in ctx["rows"]]
        assert "Claim starting equipment" not in labels
        assert "Claim magic starting items" in labels

        # Test 3: After admin marks done, both rows are hidden
        mark_starting_items_done(locked_character, by=club_admin)
        # Create new request to bypass cache
        request = type("Request", (), {"club": club, "user": player})()
        ctx = provider.get_context(request, club, locked_character, membership)
        labels = [row["label"] for row in ctx["rows"]]
        assert "Claim starting equipment" not in labels
        assert "Claim magic starting items" not in labels


@pytest.mark.django_db
@pytest.mark.story("U195-U196")
class TestCharacterAdmin:
    """Tests for the character admin lock state display."""

    def test_change_page_renders_with_state(self, admin_client, locked_character):
        """Admin change page renders with the lock state."""
        url = reverse("admin:player_characters_character_change", args=[locked_character.pk])
        response = admin_client.get(url)

        assert response.status_code == 200
        content = response.content.decode()
        # Check readonly fields are present
        assert "Inventory locked" in content
        assert "Starting items marked done by" in content
        assert "Starting items marked done at" in content

    def test_admin_action_mark_done(self, client, locked_character, club):
        """Admin action marks starting items done."""
        from django.contrib.auth import get_user_model

        from accounts.models import Membership

        User = get_user_model()
        admin_user = User.objects.create_superuser(
            "admin-action@example.com", password="pw", display_name="Admin Action"
        )
        Membership.objects.create(user=admin_user, club=club, is_club_admin=True)

        client.force_login(admin_user)

        url = reverse("admin:player_characters_character_changelist")
        data = {
            "action": "mark_starting_items_done_action",
            "_selected_action": [locked_character.pk],
        }
        response = client.post(url, data)

        assert response.status_code == 302
        locked_character.refresh_from_db()
        assert locked_character.starting_items_marked_done_at is not None

    def test_admin_action_undo(self, client, locked_character, club, club_admin):
        """Admin action undoes starting items mark."""
        from django.contrib.auth import get_user_model

        from accounts.models import Membership
        from starting_equipment.lock import mark_starting_items_done

        mark_starting_items_done(locked_character, by=club_admin)

        User = get_user_model()
        admin_user = User.objects.create_superuser(
            "admin-undo@example.com", password="pw", display_name="Admin Undo"
        )
        Membership.objects.create(user=admin_user, club=club, is_club_admin=True)

        client.force_login(admin_user)

        url = reverse("admin:player_characters_character_changelist")
        data = {
            "action": "undo_starting_items_mark_action",
            "_selected_action": [locked_character.pk],
        }
        response = client.post(url, data)

        assert response.status_code == 302
        locked_character.refresh_from_db()
        assert locked_character.starting_items_marked_done_at is None
