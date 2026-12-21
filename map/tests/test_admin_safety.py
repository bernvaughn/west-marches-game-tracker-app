"""Safety tests for map admin.

Verifies that status is read-only on existing MapRequest rows and delete
is blocked for non-requested rows.
"""

import pytest
from django.test import RequestFactory
from django.urls import reverse

from accounts.models import Membership
from map.models import MapRequest


@pytest.fixture
def rf():
    return RequestFactory()


@pytest.mark.django_db
class TestMapRequestAdminSafety:
    """Safety tests for MapRequestAdmin."""

    @pytest.fixture
    def requested_request(self, club, player, hex_map):
        membership = Membership.objects.get(user=player, club=club)
        return MapRequest.objects.create(
            club=club,
            kind="visit",
            status=MapRequest.Status.REQUESTED,
            requested_by=membership,
        )

    @pytest.fixture
    def approved_request(self, club, player, hex_map):
        membership = Membership.objects.get(user=player, club=club)
        return MapRequest.objects.create(
            club=club,
            kind="visit",
            status=MapRequest.Status.APPROVED,
            requested_by=membership,
        )

    @pytest.fixture
    def declined_request(self, club, player, hex_map):
        membership = Membership.objects.get(user=player, club=club)
        return MapRequest.objects.create(
            club=club,
            kind="visit",
            status=MapRequest.Status.DECLINED,
            requested_by=membership,
        )

    # --- Changelist and change form load ---

    @pytest.mark.parametrize(
        "request_fixture",
        ["requested_request", "approved_request", "declined_request"],
    )
    def test_changelist_loads(self, site_admin, login, request_fixture, request):
        """Changelist returns 200 and lists a request of each status."""
        client = login(site_admin)
        map_request = request.getfixturevalue(request_fixture)
        url = reverse("admin:map_maprequest_changelist")
        response = client.get(url)
        assert response.status_code == 200
        change_url = reverse("admin:map_maprequest_change", args=[map_request.pk])
        assert change_url in response.content.decode()

    @pytest.mark.parametrize(
        "request_fixture",
        ["requested_request", "approved_request", "declined_request"],
    )
    def test_change_form_loads(self, site_admin, login, request_fixture, request):
        """Change form returns 200 for all statuses."""
        client = login(site_admin)
        map_request = request.getfixturevalue(request_fixture)
        url = reverse("admin:map_maprequest_change", args=[map_request.pk])
        response = client.get(url)
        assert response.status_code == 200

    # --- Read-only fields on existing rows ---

    @pytest.mark.parametrize(
        "request_fixture",
        ["approved_request", "declined_request"],
    )
    def test_status_readonly_on_existing(self, site_admin, login, request_fixture, request):
        """status field has no input on change form for non-requested requests."""
        client = login(site_admin)
        map_request = request.getfixturevalue(request_fixture)
        url = reverse("admin:map_maprequest_change", args=[map_request.pk])
        response = client.get(url)
        content = response.content.decode()
        assert 'name="status"' not in content

    def test_status_editable_on_add(self, site_admin, login):
        """status field is editable on add form."""
        client = login(site_admin)
        url = reverse("admin:map_maprequest_add")
        response = client.get(url)
        content = response.content.decode()
        assert 'name="status"' in content

    # --- POST does not change status ---

    @pytest.mark.parametrize(
        "request_fixture",
        ["approved_request", "declined_request"],
    )
    def test_post_does_not_change_status(
        self, site_admin, login, request_fixture, request, club, player, hex_map
    ):
        """POST with forged status leaves status unchanged."""
        client = login(site_admin)
        map_request = request.getfixturevalue(request_fixture)
        original_status = map_request.status
        membership = Membership.objects.get(user=player, club=club)
        url = reverse("admin:map_maprequest_change", args=[map_request.pk])
        response = client.post(
            url,
            {
                "club": club.pk,
                "kind": "visit",
                "status": "requested",  # try to revert
                "date": "",
                "characters": [],
                "requested_by": membership.pk,
                "tile": "",
                "location": "",
                "map": "",
                "q": "",
                "r": "",
                "note": "Attempted change",
                "decided_by": "",
                "decided_at": "",
            },
        )
        assert response.status_code == 302
        map_request.refresh_from_db()
        assert map_request.status == original_status
        assert map_request.note == "Attempted change"  # editable field changes

    # --- Delete permission ---

    def _make_admin_request(self, rf, site_admin):
        request = rf.get("/admin/")
        request.user = site_admin
        return request

    def test_has_delete_permission_requested(self, site_admin, rf, requested_request):
        """has_delete_permission returns True for requested request."""
        from map.admin import MapRequestAdmin

        admin = MapRequestAdmin(MapRequest, site_admin)
        request_obj = self._make_admin_request(rf, site_admin)
        assert admin.has_delete_permission(request_obj, requested_request) is True

    @pytest.mark.parametrize(
        "request_fixture",
        ["approved_request", "declined_request"],
    )
    def test_has_delete_permission_non_requested(self, site_admin, rf, request_fixture, request):
        """has_delete_permission returns False for non-requested requests."""
        from map.admin import MapRequestAdmin

        admin = MapRequestAdmin(MapRequest, site_admin)
        map_request = request.getfixturevalue(request_fixture)
        request_obj = self._make_admin_request(rf, site_admin)
        assert admin.has_delete_permission(request_obj, map_request) is False

    def test_has_delete_permission_none_obj(self, site_admin, rf):
        """has_delete_permission with obj=None returns default (True)."""
        from map.admin import MapRequestAdmin

        admin = MapRequestAdmin(MapRequest, site_admin)
        request = self._make_admin_request(rf, site_admin)
        assert admin.has_delete_permission(request, None) is True

    @pytest.mark.parametrize(
        "request_fixture",
        ["approved_request", "declined_request"],
    )
    def test_delete_blocked_for_non_requested(self, site_admin, login, request_fixture, request):
        """POST to delete URL for non-requested request does not delete it."""
        client = login(site_admin)
        map_request = request.getfixturevalue(request_fixture)
        url = reverse("admin:map_maprequest_delete", args=[map_request.pk])
        response = client.post(url, {"post": "yes"})
        assert response.status_code in (200, 403)
        assert MapRequest.objects.filter(pk=map_request.pk).exists()

    def test_delete_allowed_for_requested(self, site_admin, login, requested_request):
        """POST to delete URL for requested request deletes it."""
        client = login(site_admin)
        url = reverse("admin:map_maprequest_delete", args=[requested_request.pk])
        response = client.post(url, {"post": "yes"})
        assert response.status_code == 302
        assert not MapRequest.objects.filter(pk=requested_request.pk).exists()

    # --- Bulk delete_selected ---

    @pytest.mark.parametrize(
        "request_fixture",
        ["approved_request", "declined_request"],
    )
    def test_bulk_delete_selected_blocked(self, site_admin, login, request_fixture, request):
        """Bulk delete_selected on non-requested request does not delete it."""
        client = login(site_admin)
        map_request = request.getfixturevalue(request_fixture)
        url = reverse("admin:map_maprequest_changelist")
        client.post(
            url,
            {
                "action": "delete_selected",
                "_selected_action": [str(map_request.pk)],
            },
        )
        assert MapRequest.objects.filter(pk=map_request.pk).exists()

    # --- decided_by/decided_at remain read-only ---

    @pytest.mark.parametrize(
        "request_fixture",
        ["requested_request", "approved_request", "declined_request"],
    )
    def test_decided_stamps_readonly(self, site_admin, login, request_fixture, request):
        """decided_by and decided_at are always read-only."""
        client = login(site_admin)
        map_request = request.getfixturevalue(request_fixture)
        url = reverse("admin:map_maprequest_change", args=[map_request.pk])
        response = client.get(url)
        content = response.content.decode()
        assert 'name="decided_by"' not in content
        assert 'name="decided_at"' not in content
