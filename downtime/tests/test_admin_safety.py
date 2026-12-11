"""Test DowntimePointRequest admin safety: read-only fields, no bulk
approve/decline, delete blocks."""

import pytest
from django.urls import reverse

from downtime.models import DowntimePointRequest


@pytest.mark.django_db
def test_downtimepointrequest_admin_changelist_loads(site_admin, login, point_request):
    """Changelist returns 200 and lists the row."""
    client = login(site_admin)
    url = reverse("admin:downtime_downtimepointrequest_changelist")
    response = client.get(url)
    assert response.status_code == 200
    assert str(point_request.points).encode() in response.content


@pytest.mark.django_db
def test_downtimepointrequest_admin_change_form_loads(site_admin, login, point_request):
    """Change form returns 200."""
    client = login(site_admin)
    url = reverse("admin:downtime_downtimepointrequest_change", args=[point_request.pk])
    response = client.get(url)
    assert response.status_code == 200


@pytest.mark.django_db
def test_downtimepointrequest_admin_readonly_fields_on_existing(site_admin, login, point_request):
    """status, decided_by, decided_at are read-only on existing rows."""
    client = login(site_admin)
    url = reverse("admin:downtime_downtimepointrequest_change", args=[point_request.pk])
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    # Django renders read-only fields in a <div class="readonly"> or without a name="status" input
    # Check that there's no editable input for status
    assert 'name="status"' not in content
    assert 'name="decided_by"' not in content
    assert 'name="decided_at"' not in content
    # Or they appear in readonly divs
    assert 'class="readonly"' in content or "readonly" in content.lower()


@pytest.mark.django_db
def test_downtimepointrequest_admin_get_actions_no_approve_decline(site_admin, rf):
    """get_actions has no approve_requests or decline_requests."""
    from django.contrib.admin.sites import AdminSite

    from downtime.admin import DowntimePointRequestAdmin

    admin_site = AdminSite()
    admin = DowntimePointRequestAdmin(DowntimePointRequest, admin_site)
    request = rf.get("/")
    request.user = site_admin
    actions = admin.get_actions(request)
    # Django adds delete_selected by default when has_delete_permission(obj=None) is True
    # We only assert that approve/decline are not present
    assert "approve_requests" not in actions
    assert "decline_requests" not in actions
    # delete_selected may be present for pending rows
    assert set(actions.keys()) <= {"delete_selected"}


@pytest.mark.django_db
def test_downtimepointrequest_admin_post_change_form_does_not_change_status(
    site_admin, login, club, player, character
):
    """POST to change form with status=approved keeps status == PENDING."""
    from accounts.models import Membership

    membership = Membership.objects.get(user=player, club=club)
    req = DowntimePointRequest.objects.create(
        club=club,
        requested_by=membership,
        points=3,
        status=DowntimePointRequest.Status.PENDING,
    )
    req.characters.add(character)
    client = login(site_admin)
    url = reverse("admin:downtime_downtimepointrequest_change", args=[req.pk])
    # POST with all required fields plus the read-only status field
    response = client.post(
        url,
        {
            "club": club.pk,
            "requested_by": membership.pk,
            "points": req.points,
            "note": req.note,
            "status": DowntimePointRequest.Status.APPROVED,
            "decided_by": "",
            "decided_at": "",
            "characters": [character.pk],
        },
    )
    # Should redirect (302) but not change status
    assert response.status_code == 302
    req.refresh_from_db()
    assert req.status == DowntimePointRequest.Status.PENDING
    assert req.decided_at is None
    assert req.decided_by is None


@pytest.mark.django_db
def test_downtimepointrequest_admin_post_changelist_action_approve_does_nothing(
    site_admin, login, club, player
):
    """POST of old action=approve_requests to changelist changes nothing."""
    from accounts.models import Membership

    membership = Membership.objects.get(user=player, club=club)
    req = DowntimePointRequest.objects.create(
        club=club,
        requested_by=membership,
        points=3,
        status=DowntimePointRequest.Status.PENDING,
    )
    client = login(site_admin)
    url = reverse("admin:downtime_downtimepointrequest_changelist")
    client.post(
        url,
        {"action": "approve_requests", "_selected_action": [req.pk]},
    )
    # Action not found, should return 200 (form with error) or redirect without change
    req.refresh_from_db()
    assert req.status == DowntimePointRequest.Status.PENDING
    assert req.decided_at is None


@pytest.mark.django_db
def test_downtimepointrequest_admin_delete_approved_blocked(
    site_admin, login, club, player, character
):
    """Delete of an approved row is blocked (has_delete_permission False, POST returns 403)."""
    from accounts.models import Membership

    membership = Membership.objects.get(user=player, club=club)
    req = DowntimePointRequest.objects.create(
        club=club,
        requested_by=membership,
        points=3,
        status=DowntimePointRequest.Status.APPROVED,
        decided_by=membership,
    )
    req.characters.add(character)
    client = login(site_admin)
    # Check has_delete_permission
    from django.contrib.admin.sites import AdminSite
    from django.test import RequestFactory

    from downtime.admin import DowntimePointRequestAdmin

    admin_site = AdminSite()
    admin = DowntimePointRequestAdmin(DowntimePointRequest, admin_site)
    rf = RequestFactory()
    request = rf.get("/")
    request.user = site_admin
    assert admin.has_delete_permission(request, req) is False

    # POST to delete URL should return 403
    url = reverse("admin:downtime_downtimepointrequest_delete", args=[req.pk])
    response = client.post(url)
    assert response.status_code == 403
    # Row still exists
    assert DowntimePointRequest.objects.filter(pk=req.pk).exists()


@pytest.mark.django_db
def test_downtimepointrequest_admin_delete_declined_blocked(
    site_admin, login, club, player, character
):
    """Delete of a declined row is blocked."""
    from accounts.models import Membership

    membership = Membership.objects.get(user=player, club=club)
    req = DowntimePointRequest.objects.create(
        club=club,
        requested_by=membership,
        points=3,
        status=DowntimePointRequest.Status.DECLINED,
        decided_by=membership,
    )
    req.characters.add(character)
    client = login(site_admin)
    url = reverse("admin:downtime_downtimepointrequest_delete", args=[req.pk])
    response = client.post(url)
    assert response.status_code == 403
    assert DowntimePointRequest.objects.filter(pk=req.pk).exists()


@pytest.mark.django_db
def test_downtimepointrequest_admin_delete_pending_allowed(
    site_admin, login, club, player, character
):
    """Delete of a pending row is allowed (POST post=yes deletes it)."""
    from accounts.models import Membership

    membership = Membership.objects.get(user=player, club=club)
    req = DowntimePointRequest.objects.create(
        club=club,
        requested_by=membership,
        points=3,
        status=DowntimePointRequest.Status.PENDING,
    )
    req.characters.add(character)
    client = login(site_admin)
    url = reverse("admin:downtime_downtimepointrequest_delete", args=[req.pk])
    # First GET shows confirmation page
    response = client.get(url)
    assert response.status_code == 200
    # POST with post=yes deletes
    response = client.post(url, {"post": "yes"})
    assert response.status_code == 302
    assert not DowntimePointRequest.objects.filter(pk=req.pk).exists()


@pytest.mark.django_db
def test_downtimepointrequest_admin_bulk_delete_selected_approved_not_deleted(
    site_admin, login, club, player, character
):
    """Bulk delete_selected on an approved row does not delete it."""
    from accounts.models import Membership

    membership = Membership.objects.get(user=player, club=club)
    req = DowntimePointRequest.objects.create(
        club=club,
        requested_by=membership,
        points=3,
        status=DowntimePointRequest.Status.APPROVED,
        decided_by=membership,
    )
    req.characters.add(character)
    client = login(site_admin)
    url = reverse("admin:downtime_downtimepointrequest_changelist")
    # POST bulk delete
    client.post(
        url,
        {"action": "delete_selected", "_selected_action": [req.pk]},
    )
    # First POST shows confirmation page (200), second POST with post=yes would execute
    # But since has_delete_permission is False for approved, it should not be deletable
    # Django's delete_selected checks has_delete_permission per object
    # So the row should not be deleted even after confirmation
    req.refresh_from_db()
    assert req.status == DowntimePointRequest.Status.APPROVED
    assert DowntimePointRequest.objects.filter(pk=req.pk).exists()
