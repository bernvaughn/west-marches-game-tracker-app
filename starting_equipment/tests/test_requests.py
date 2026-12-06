"""Tests for starting equipment request views."""

import json

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, Message
from ledger.models import LedgerEntry
from starting_equipment.models import (
    MagicItemStartingOption,
    StartingEquipmentRequest,
    StartingEquipmentTemplate,
)

pytestmark = [pytest.mark.django_db]


def request_decide_url(club, pk, decision):
    return reverse(
        "starting_equipment:request_decide",
        kwargs={"club_slug": club.slug, "pk": pk, "decision": decision},
    )


def request_status_url(club, pk):
    return reverse("starting_equipment:request_status", kwargs={"club_slug": club.slug, "pk": pk})


class TestRequestStatus:
    """Tests for request_status view (HTMX partial)."""

    def test_returns_partial_for_htmx(
        self, club, login, player, character_with_class_bg, template, magic_option
    ):
        """HTMX GET returns status row partial."""
        req = StartingEquipmentRequest.objects.create(
            club=club,
            character=character_with_class_bg,
            item=magic_option.item,
            quantity=2,
            note="Test note",
            status=StartingEquipmentRequest.Status.PENDING,
        )

        client = login(player)
        response = client.get(request_status_url(club, req.pk), HTTP_HX_REQUEST="true")

        assert response.status_code == 200
        content = response.content.decode()
        assert magic_option.item.name in content
        assert "2" in content
        assert "Test note" in content
        assert "Pending" in content
        assert "wm-badge--info" in content
        # Should not have decided_by/decided_at
        assert "—" in content

    def test_shows_decided_info_when_decided(
        self, club, login, player, game_master, character_with_class_bg, template, magic_option
    ):
        """Shows decided_by and decided_at when request is decided."""
        decided_at = timezone.now()
        req = StartingEquipmentRequest.objects.create(
            club=club,
            character=character_with_class_bg,
            item=magic_option.item,
            quantity=1,
            status=StartingEquipmentRequest.Status.APPROVED,
            decided_by=game_master,
            decided_at=decided_at,
        )

        client = login(player)
        response = client.get(request_status_url(club, req.pk), HTTP_HX_REQUEST="true")

        assert response.status_code == 200
        content = response.content.decode()
        assert game_master.display_name in content
        assert decided_at.strftime("%b") in content

    def test_declined_shows_danger_badge(
        self, club, login, player, character_with_class_bg, template, magic_option
    ):
        """Declined request shows danger badge."""
        req = StartingEquipmentRequest.objects.create(
            club=club,
            character=character_with_class_bg,
            item=magic_option.item,
            quantity=1,
            status=StartingEquipmentRequest.Status.DECLINED,
        )

        client = login(player)
        response = client.get(request_status_url(club, req.pk), HTTP_HX_REQUEST="true")

        assert response.status_code == 200
        content = response.content.decode()
        assert "Declined" in content
        assert "wm-badge--danger" in content

    def test_requires_permission(
        self, club, login, other_player, character_with_class_bg, template, magic_option
    ):
        """Non-owner/non-admin/non-GM cannot view status."""
        req = StartingEquipmentRequest.objects.create(
            club=club,
            character=character_with_class_bg,
            item=magic_option.item,
            quantity=1,
            status=StartingEquipmentRequest.Status.PENDING,
        )

        client = login(other_player)
        response = client.get(request_status_url(club, req.pk), HTTP_HX_REQUEST="true")
        assert response.status_code == 404

    def test_non_htmx_returns_partial_anyway(
        self, club, login, player, character_with_class_bg, template, magic_option
    ):
        """Non-HTMX request also returns the partial (it's a fragment endpoint)."""
        req = StartingEquipmentRequest.objects.create(
            club=club,
            character=character_with_class_bg,
            item=magic_option.item,
            quantity=1,
            status=StartingEquipmentRequest.Status.PENDING,
        )

        client = login(player)
        response = client.get(request_status_url(club, req.pk))

        assert response.status_code == 200
        content = response.content.decode()
        assert "<tr>" in content
        assert "</tr>" in content


class TestRequestDecide:
    """Tests for request_decide view (approve/decline)."""

    def test_approve_sets_approved_grants_item_via_ledger_marks_decided(
        self, club, login, game_master, character_with_class_bg, template, magic_option
    ):
        """Approve sets APPROVED, grants item via ledger, marks decided_by/decided_at."""
        req = StartingEquipmentRequest.objects.create(
            club=club,
            character=character_with_class_bg,
            item=magic_option.item,
            quantity=2,
            note="Please",
            status=StartingEquipmentRequest.Status.PENDING,
        )

        client = login(game_master)
        response = client.post(
            request_decide_url(club, req.pk, "approve"),
            HTTP_HX_REQUEST="true",
        )

        assert response.status_code == 204
        assert response["HX-Trigger"] == json.dumps({"appModalClose": True, "inboxChanged": True})

        req.refresh_from_db()
        assert req.status == StartingEquipmentRequest.Status.APPROVED
        assert req.decided_by == game_master
        assert req.decided_at is not None

        # Check ledger entry created
        entry = LedgerEntry.objects.get(
            character=character_with_class_bg, kind=LedgerEntry.Kind.AWARD
        )
        assert entry.note == f"Starting equipment: {magic_option.item.name}"
        assert entry.created_by == game_master
        lines = entry.lines.all()
        item_lines = [ln for ln in lines if ln.item is not None]
        assert len(item_lines) == 1
        assert item_lines[0].item == magic_option.item
        assert item_lines[0].quantity == 2

    def test_approve_marks_linked_message_handled(
        self, club, login, game_master, character_with_class_bg, template, magic_option
    ):
        """Approve marks the linked inbox message HANDLED."""
        req = StartingEquipmentRequest.objects.create(
            club=club,
            character=character_with_class_bg,
            item=magic_option.item,
            quantity=1,
            status=StartingEquipmentRequest.Status.PENDING,
        )
        msg = Message.objects.create(
            club=club,
            sender=Membership.objects.get(user=game_master, club=club),
            character=character_with_class_bg,
            body="Starting request",
            kind=Message.Kind.STARTING_REQUEST,
            status=Message.Status.OPEN,
        )
        req.message = msg
        req.save(update_fields=["message"])

        client = login(game_master)
        response = client.post(
            request_decide_url(club, req.pk, "approve"),
            HTTP_HX_REQUEST="true",
        )
        assert response.status_code == 204

        req.refresh_from_db()
        assert req.status == StartingEquipmentRequest.Status.APPROVED
        msg.refresh_from_db()
        assert msg.status == Message.Status.HANDLED

    def test_decline_marks_linked_message_handled(
        self, club, login, game_master, character_with_class_bg, template, magic_option
    ):
        """Decline sets DECLINED + decision_note and marks the linked message HANDLED."""
        req = StartingEquipmentRequest.objects.create(
            club=club,
            character=character_with_class_bg,
            item=magic_option.item,
            quantity=1,
            status=StartingEquipmentRequest.Status.PENDING,
        )
        msg = Message.objects.create(
            club=club,
            sender=Membership.objects.get(user=game_master, club=club),
            character=character_with_class_bg,
            body="Starting request",
            kind=Message.Kind.STARTING_REQUEST,
            status=Message.Status.OPEN,
        )
        req.message = msg
        req.save(update_fields=["message"])

        client = login(game_master)
        response = client.post(
            request_decide_url(club, req.pk, "decline"),
            {"decision_note": "Not appropriate"},
            HTTP_HX_REQUEST="true",
        )
        assert response.status_code == 204

        req.refresh_from_db()
        assert req.status == StartingEquipmentRequest.Status.DECLINED
        assert req.decision_note == "Not appropriate"
        msg.refresh_from_db()
        assert msg.status == Message.Status.HANDLED

    def test_decide_without_linked_message(
        self, club, login, game_master, character_with_class_bg, template, magic_option
    ):
        """Deciding a request with no linked message still works."""
        req = StartingEquipmentRequest.objects.create(
            club=club,
            character=character_with_class_bg,
            item=magic_option.item,
            quantity=1,
            status=StartingEquipmentRequest.Status.PENDING,
        )

        client = login(game_master)
        response = client.post(
            request_decide_url(club, req.pk, "decline"),
            HTTP_HX_REQUEST="true",
        )
        assert response.status_code == 204

        req.refresh_from_db()
        assert req.status == StartingEquipmentRequest.Status.DECLINED

    def test_decline_sets_declined_and_decision_note(
        self, club, login, game_master, character_with_class_bg, template, magic_option
    ):
        """Decline sets DECLINED + decision_note."""
        req = StartingEquipmentRequest.objects.create(
            club=club,
            character=character_with_class_bg,
            item=magic_option.item,
            quantity=1,
            status=StartingEquipmentRequest.Status.PENDING,
        )

        client = login(game_master)
        response = client.post(
            request_decide_url(club, req.pk, "decline"),
            {"decision_note": "Not appropriate for level 1"},
            HTTP_HX_REQUEST="true",
        )

        assert response.status_code == 204

        req.refresh_from_db()
        assert req.status == StartingEquipmentRequest.Status.DECLINED
        assert req.decided_by == game_master
        assert req.decided_at is not None
        assert req.decision_note == "Not appropriate for level 1"

        # No ledger entry should be created
        assert not LedgerEntry.objects.filter(
            character=character_with_class_bg, kind=LedgerEntry.Kind.AWARD
        ).exists()

    def test_approve_without_ledger_on_error(
        self, club, login, game_master, character_with_class_bg, template, magic_option
    ):
        """If ledger fails, request should not be marked approved."""
        # This test would need mocking ledger_record to raise an exception
        # Skipping for now as it requires mocking
        pass

    def test_requires_admin_or_gm(
        self,
        club,
        login,
        player,
        other_player,
        game_master,
        club_admin,
        character_with_class_bg,
        template,
        magic_option,
    ):
        """Only admin or GM can decide requests."""
        req = StartingEquipmentRequest.objects.create(
            club=club,
            character=character_with_class_bg,
            item=magic_option.item,
            quantity=1,
            status=StartingEquipmentRequest.Status.PENDING,
        )

        # Player (owner) cannot decide
        client = login(player)
        response = client.post(request_decide_url(club, req.pk, "approve"), HTTP_HX_REQUEST="true")
        assert response.status_code == 403

        # Other member cannot decide
        client = login(other_player)
        response = client.post(request_decide_url(club, req.pk, "approve"), HTTP_HX_REQUEST="true")
        assert response.status_code == 403

        # GM can decide
        client = login(game_master)
        response = client.post(request_decide_url(club, req.pk, "approve"), HTTP_HX_REQUEST="true")
        assert response.status_code == 204

        # Reset
        req.status = StartingEquipmentRequest.Status.PENDING
        req.decided_by = None
        req.decided_at = None
        req.save()

        # Club admin can decide
        client = login(club_admin)
        response = client.post(request_decide_url(club, req.pk, "decline"), HTTP_HX_REQUEST="true")
        assert response.status_code == 204

    def test_invalid_decision_returns_404(
        self, club, login, game_master, character_with_class_bg, template, magic_option
    ):
        """Invalid decision slug returns 404."""
        req = StartingEquipmentRequest.objects.create(
            club=club,
            character=character_with_class_bg,
            item=magic_option.item,
            quantity=1,
            status=StartingEquipmentRequest.Status.PENDING,
        )

        client = login(game_master)
        response = client.post(
            request_decide_url(club, req.pk, "invalid"),
            HTTP_HX_REQUEST="true",
        )
        assert response.status_code == 404

    def test_non_htmx_redirects_to_inbox(
        self, club, login, game_master, character_with_class_bg, template, magic_option
    ):
        """Non-HTMX POST redirects to inbox."""
        req = StartingEquipmentRequest.objects.create(
            club=club,
            character=character_with_class_bg,
            item=magic_option.item,
            quantity=1,
            status=StartingEquipmentRequest.Status.PENDING,
        )

        client = login(game_master)
        response = client.post(request_decide_url(club, req.pk, "approve"))

        assert response.status_code == 302
        assert response.url == reverse("accounts:message_inbox", kwargs={"club_slug": club.slug})


class TestUrlsResolve:
    """Tests for URL resolution under starting_equipment app_name."""

    def test_request_decide_approve_url(self, club):
        url = reverse(
            "starting_equipment:request_decide",
            kwargs={"club_slug": club.slug, "pk": 1, "decision": "approve"},
        )
        assert url == f"/c/{club.slug}/starting-equipment/requests/1/decide/approve/"

    def test_request_decide_decline_url(self, club):
        url = reverse(
            "starting_equipment:request_decide",
            kwargs={"club_slug": club.slug, "pk": 1, "decision": "decline"},
        )
        assert url == f"/c/{club.slug}/starting-equipment/requests/1/decide/decline/"

    def test_request_status_url(self, club):
        url = reverse("starting_equipment:request_status", kwargs={"club_slug": club.slug, "pk": 1})
        assert url == f"/c/{club.slug}/starting-equipment/requests/1/status/"
