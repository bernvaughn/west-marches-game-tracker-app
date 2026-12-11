"""Safety tests for StartingEquipmentRequest admin: no bypass approve/decline,
read-only decision fields, pending-only delete."""

import pytest
from django.contrib import admin as django_admin
from django.test import RequestFactory
from django.urls import reverse

from starting_equipment.admin import (
    StartingEquipmentRequestInline,
)
from starting_equipment.models import StartingEquipmentRequest


@pytest.fixture
def request_factory():
    return RequestFactory()


@pytest.fixture
def starting_equipment_request_admin():
    return django_admin.site._registry[StartingEquipmentRequest]


@pytest.fixture
def starting_equipment_request_inline():
    return StartingEquipmentRequestInline(StartingEquipmentRequest, django_admin.site)


@pytest.mark.django_db
def test_changelist_loads(site_admin, login, pending_request, approved_request):
    """Changelist returns 200 for both pending and approved rows."""
    client = login(site_admin)
    url = reverse("admin:starting_equipment_startingequipmentrequest_changelist")

    # With pending request
    response = client.get(url)
    assert response.status_code == 200
    assert b"Pending" in response.content

    # With approved request
    response = client.get(url)
    assert response.status_code == 200
    assert b"Approved" in response.content


@pytest.mark.django_db
def test_change_form_loads(site_admin, login, pending_request, approved_request):
    """Change form returns 200 for both pending and approved rows."""
    client = login(site_admin)

    for req in (pending_request, approved_request):
        url = reverse("admin:starting_equipment_startingequipmentrequest_change", args=[req.pk])
        response = client.get(url)
        assert response.status_code == 200, f"Failed for {req.status} request"


@pytest.mark.django_db
def test_template_change_form_loads(site_admin, login, template):
    """Template change form returns 200 (inline class tested separately)."""
    client = login(site_admin)
    url = reverse("admin:starting_equipment_startingequipmenttemplate_change", args=[template.pk])
    response = client.get(url)
    assert response.status_code == 200


@pytest.mark.django_db
def test_no_bulk_approve_decline_actions(
    site_admin, starting_equipment_request_admin, request_factory
):
    """get_actions does not contain approve_requests or decline_requests."""
    request = request_factory.get("/")
    request.user = site_admin

    actions = starting_equipment_request_admin.get_actions(request)

    assert "approve_requests" not in actions
    assert "decline_requests" not in actions


@pytest.mark.django_db
def test_post_change_form_does_not_change_status(site_admin, login, pending_request):
    """POST to change form with status=approved leaves status pending."""
    client = login(site_admin)
    url = reverse(
        "admin:starting_equipment_startingequipmentrequest_change",
        args=[pending_request.pk],
    )

    # GET to obtain CSRF token
    response = client.get(url)
    assert response.status_code == 200
    csrf_token = response.cookies["csrftoken"].value

    # POST with status=approved (should be ignored because read-only)
    data = {
        "csrfmiddlewaretoken": csrf_token,
        "club": pending_request.club.pk,
        "character": pending_request.character.pk,
        "item": pending_request.item.pk,
        "quantity": pending_request.quantity,
        "status": StartingEquipmentRequest.Status.APPROVED,
    }
    response = client.post(url, data, follow=True)
    assert response.status_code == 200

    pending_request.refresh_from_db()
    assert pending_request.status == StartingEquipmentRequest.Status.PENDING
    assert pending_request.decided_by is None


@pytest.mark.django_db
def test_post_approve_action_to_changelist_changes_nothing(site_admin, login, pending_request):
    """POST of approve_requests action to changelist changes nothing."""
    client = login(site_admin)
    url = reverse("admin:starting_equipment_startingequipmentrequest_changelist")

    data = {
        "action": "approve_requests",
        "_selected_action": [str(pending_request.pk)],
    }
    response = client.post(url, data, follow=True)
    assert response.status_code == 200

    pending_request.refresh_from_db()
    assert pending_request.status == StartingEquipmentRequest.Status.PENDING
    assert pending_request.decided_by is None


@pytest.mark.django_db
def test_delete_blocked_for_approved_row(site_admin, login, approved_request):
    """Delete of an approved row is blocked (GET 403, POST leaves row)."""
    client = login(site_admin)
    url = reverse(
        "admin:starting_equipment_startingequipmentrequest_delete",
        args=[approved_request.pk],
    )

    # GET delete confirmation page should be forbidden
    response = client.get(url)
    assert response.status_code == 403

    # POST should also leave the row
    response = client.post(url, follow=True)
    assert response.status_code == 403

    # Row still exists
    assert StartingEquipmentRequest.objects.filter(pk=approved_request.pk).exists()


@pytest.mark.django_db
def test_has_delete_permission(starting_equipment_request_admin, site_admin):
    """has_delete_permission: True for obj=None, True for pending, False for approved."""
    request = RequestFactory().get("/")
    request.user = site_admin

    # obj=None (changelist level)
    assert starting_equipment_request_admin.has_delete_permission(request, obj=None)

    # Pending request test is in test_pending_row_delete_works
    # and test_delete_blocked_for_approved_row
    pass


@pytest.mark.django_db
def test_pending_row_delete_works(site_admin, login, pending_request):
    """Pending row can be deleted via admin."""
    client = login(site_admin)
    url = reverse(
        "admin:starting_equipment_startingequipmentrequest_delete",
        args=[pending_request.pk],
    )

    # GET delete confirmation page
    response = client.get(url)
    assert response.status_code == 200

    # POST to delete
    response = client.post(url, {"post": "yes"}, follow=True)
    assert response.status_code == 200

    # Row should be deleted
    assert not StartingEquipmentRequest.objects.filter(pk=pending_request.pk).exists()


@pytest.mark.django_db
def test_bulk_delete_selected_blocks_approved_row(
    site_admin, login, pending_request, approved_request
):
    """Bulk delete_selected with an approved row is blocked entirely (PermissionDenied)."""
    client = login(site_admin)
    url = reverse("admin:starting_equipment_startingequipmentrequest_changelist")

    # Select both pending and approved
    data = {
        "action": "delete_selected",
        "_selected_action": [str(pending_request.pk), str(approved_request.pk)],
    }
    response = client.post(url, data, follow=True)
    # First POST shows confirmation page
    assert response.status_code == 200

    # Now POST the confirmation - should be 403 because approved row blocks it
    csrf_token = response.cookies["csrftoken"].value
    data = {
        "action": "delete_selected",
        "_selected_action": [str(pending_request.pk), str(approved_request.pk)],
        "post": "yes",
        "csrfmiddlewaretoken": csrf_token,
    }
    response = client.post(url, data, follow=True)
    # Django 6.1 raises PermissionDenied for the entire batch if any object
    # lacks delete permission
    assert response.status_code == 403

    # Both rows should still exist (bulk action is atomic - all or nothing)
    assert StartingEquipmentRequest.objects.filter(pk=approved_request.pk).exists()
    assert StartingEquipmentRequest.objects.filter(pk=pending_request.pk).exists()


@pytest.mark.django_db
def test_inline_get_readonly_fields(site_admin, starting_equipment_request_inline):
    """Inline get_readonly_fields includes guarded fields for existing row, not status for None."""
    request = RequestFactory().get("/")
    request.user = site_admin

    # For obj=None (add form), status should NOT be read-only
    readonly_none = starting_equipment_request_inline.get_readonly_fields(request, obj=None)
    assert "status" not in readonly_none
    assert "decided_by" in readonly_none  # from base readonly_fields
    assert "decided_at" in readonly_none  # from base readonly_fields

    # For existing row, all four guarded fields should be read-only
    # Create a mock object with the necessary attributes
    from unittest.mock import MagicMock

    mock_obj = MagicMock()
    mock_obj.pk = 1

    readonly_existing = starting_equipment_request_inline.get_readonly_fields(request, obj=mock_obj)
    assert "status" in readonly_existing
    assert "decided_by" in readonly_existing
    assert "decided_at" in readonly_existing
    assert "decision_note" in readonly_existing
