"""Safety tests for agent_access admin.

Verifies that status and decision fields are read-only on existing rows,
ProposedLineInline is read-only when batch is not pending, and delete is
blocked for non-pending rows.
"""

import pytest
from django.test import RequestFactory
from django.urls import reverse

from accounts.models import User
from agent_access.models import (
    AgentConnection,
    ProposedBatch,
    ProposedChange,
    ProposedItem,
    ProposedLine,
)
from items.models import Item


@pytest.fixture
def user(club):
    return User.objects.create_user("agent@example.com", password="pw", display_name="Agent User")


@pytest.fixture
def connection(club, user):
    return AgentConnection.objects.create(
        club=club,
        user=user,
        label="Test Connection",
        token_hash="abc123",
        token_prefix="abc123",
    )


@pytest.fixture
def batch(club, connection, user):
    return ProposedBatch.objects.create(
        club=club,
        connection=connection,
        user=user,
        date="2024-01-15",
        idempotency_key="test-key",
    )


@pytest.fixture
def rf():
    return RequestFactory()


@pytest.mark.django_db
class TestProposedBatchAdminSafety:
    """Safety tests for ProposedBatchAdmin."""

    @pytest.fixture
    def pending_batch(self, club, connection, user):
        return ProposedBatch.objects.create(
            club=club,
            connection=connection,
            user=user,
            date="2024-01-15",
            idempotency_key="pending-key",
        )

    @pytest.fixture
    def confirmed_batch(self, club, connection, user):
        return ProposedBatch.objects.create(
            club=club,
            connection=connection,
            user=user,
            date="2024-01-15",
            idempotency_key="confirmed-key",
            status=ProposedBatch.Status.CONFIRMED,
        )

    @pytest.fixture
    def discarded_batch(self, club, connection, user):
        return ProposedBatch.objects.create(
            club=club,
            connection=connection,
            user=user,
            date="2024-01-15",
            idempotency_key="discarded-key",
            status=ProposedBatch.Status.DISCARDED,
        )

    @pytest.fixture
    def reversed_batch(self, club, connection, user):
        return ProposedBatch.objects.create(
            club=club,
            connection=connection,
            user=user,
            date="2024-01-15",
            idempotency_key="reversed-key",
            status=ProposedBatch.Status.REVERSED,
        )

    # --- Changelist and change form load ---

    @pytest.mark.parametrize(
        "batch_fixture",
        ["pending_batch", "confirmed_batch", "discarded_batch", "reversed_batch"],
    )
    def test_changelist_loads(self, site_admin, login, batch_fixture, request):
        """Changelist returns 200 for all statuses."""
        client = login(site_admin)
        url = reverse("admin:agent_access_proposedbatch_changelist")
        response = client.get(url)
        assert response.status_code == 200

    @pytest.mark.parametrize(
        "batch_fixture",
        ["pending_batch", "confirmed_batch", "discarded_batch", "reversed_batch"],
    )
    def test_change_form_loads(self, site_admin, login, batch_fixture, request):
        """Change form returns 200 for all statuses."""
        client = login(site_admin)
        batch = request.getfixturevalue(batch_fixture)
        url = reverse("admin:agent_access_proposedbatch_change", args=[batch.pk])
        response = client.get(url)
        assert response.status_code == 200

    # --- Read-only fields on existing rows ---

    @pytest.mark.parametrize(
        "batch_fixture",
        ["confirmed_batch", "discarded_batch", "reversed_batch"],
    )
    def test_status_readonly_on_existing(self, site_admin, login, batch_fixture, request):
        """status field has no input on change form for non-pending batches."""
        client = login(site_admin)
        batch = request.getfixturevalue(batch_fixture)
        url = reverse("admin:agent_access_proposedbatch_change", args=[batch.pk])
        response = client.get(url)
        content = response.content.decode()
        assert 'name="status"' not in content

    def test_status_editable_on_add(self, site_admin, login):
        """status field is editable on add form."""
        client = login(site_admin)
        url = reverse("admin:agent_access_proposedbatch_add")
        response = client.get(url)
        content = response.content.decode()
        assert 'name="status"' in content

    @pytest.mark.parametrize(
        "batch_fixture",
        ["confirmed_batch", "discarded_batch", "reversed_batch"],
    )
    def test_confirmed_by_reversed_by_readonly(self, site_admin, login, batch_fixture, request):
        """confirmed_by and reversed_by are read-only on existing rows."""
        client = login(site_admin)
        batch = request.getfixturevalue(batch_fixture)
        url = reverse("admin:agent_access_proposedbatch_change", args=[batch.pk])
        response = client.get(url)
        content = response.content.decode()
        assert 'name="confirmed_by"' not in content
        assert 'name="reversed_by"' not in content

    # --- POST does not change status/decision fields ---

    @pytest.mark.parametrize(
        "batch_fixture",
        ["confirmed_batch", "discarded_batch", "reversed_batch"],
    )
    def test_post_does_not_change_status(
        self, site_admin, login, batch_fixture, request, character, item
    ):
        """POST with forged status leaves status unchanged."""
        client = login(site_admin)
        batch = request.getfixturevalue(batch_fixture)
        original_status = batch.status
        # Create a line for this batch
        line = ProposedLine.objects.create(
            batch=batch, character=character, item=item, quantity=1, coins=100, date="2024-01-15"
        )
        url = reverse("admin:agent_access_proposedbatch_change", args=[batch.pk])
        response = client.post(
            url,
            {
                "club": batch.club.pk,
                "connection": batch.connection.pk,
                "user": batch.user.pk,
                "date": "2024-01-15",
                "idempotency_key": batch.idempotency_key,
                "status": "pending",  # try to revert
                "source_notes": "Attempted change",
                "confirmed_by": "",
                "reversed_by": "",
                # Inline management form
                "lines-TOTAL_FORMS": "1",
                "lines-INITIAL_FORMS": "1",
                "lines-MIN_NUM_FORMS": "0",
                "lines-MAX_NUM_FORMS": "1000",
                "lines-0-id": line.pk,
                "lines-0-batch": batch.pk,
                "lines-0-character": line.character.pk,
                "lines-0-item": line.item.pk,
                "lines-0-proposed_item": "",
                "lines-0-date": "2024-01-15",
                "lines-0-quantity": "1",
                "lines-0-coins": "100",
                "lines-0-note": "",
            },
        )
        assert response.status_code == 302
        batch.refresh_from_db()
        assert batch.status == original_status
        assert batch.source_notes == "Attempted change"

    # --- Delete permission ---

    def _make_admin_request(self, rf, site_admin, obj=None):
        """Create a request object with site_admin as user."""
        request = rf.get("/admin/")
        request.user = site_admin
        return request

    def test_has_delete_permission_pending(self, site_admin, rf, pending_batch):
        """has_delete_permission returns True for pending batch."""
        from agent_access.admin import ProposedBatchAdmin

        admin = ProposedBatchAdmin(ProposedBatch, site_admin)
        request = self._make_admin_request(rf, site_admin)
        assert admin.has_delete_permission(request, pending_batch) is True

    @pytest.mark.parametrize(
        "batch_fixture",
        ["confirmed_batch", "discarded_batch", "reversed_batch"],
    )
    def test_has_delete_permission_non_pending(self, site_admin, rf, batch_fixture, request):
        """has_delete_permission returns False for non-pending batches."""
        from agent_access.admin import ProposedBatchAdmin

        admin = ProposedBatchAdmin(ProposedBatch, site_admin)
        batch = request.getfixturevalue(batch_fixture)
        request_obj = self._make_admin_request(rf, site_admin)
        assert admin.has_delete_permission(request_obj, batch) is False

    def test_has_delete_permission_none_obj(self, site_admin, rf):
        """has_delete_permission with obj=None returns default (True)."""
        from agent_access.admin import ProposedBatchAdmin

        admin = ProposedBatchAdmin(ProposedBatch, site_admin)
        request = self._make_admin_request(rf, site_admin)
        assert admin.has_delete_permission(request, None) is True

    @pytest.mark.parametrize(
        "batch_fixture",
        ["confirmed_batch", "discarded_batch", "reversed_batch"],
    )
    def test_delete_blocked_for_non_pending(self, site_admin, login, batch_fixture, request):
        """POST to delete URL for non-pending batch does not delete it."""
        client = login(site_admin)
        batch = request.getfixturevalue(batch_fixture)
        url = reverse("admin:agent_access_proposedbatch_delete", args=[batch.pk])
        response = client.post(url, {"post": "yes"})
        assert response.status_code in (200, 403)
        assert ProposedBatch.objects.filter(pk=batch.pk).exists()

    def test_delete_allowed_for_pending(self, site_admin, login, pending_batch):
        """POST to delete URL for pending batch deletes it."""
        client = login(site_admin)
        url = reverse("admin:agent_access_proposedbatch_delete", args=[pending_batch.pk])
        response = client.post(url, {"post": "yes"})
        assert response.status_code == 302
        assert not ProposedBatch.objects.filter(pk=pending_batch.pk).exists()

    # --- Bulk delete_selected ---

    @pytest.mark.parametrize(
        "batch_fixture",
        ["confirmed_batch", "discarded_batch", "reversed_batch"],
    )
    def test_bulk_delete_selected_blocked(self, site_admin, login, batch_fixture, request):
        """Bulk delete_selected on non-pending batch does not delete it."""
        client = login(site_admin)
        batch = request.getfixturevalue(batch_fixture)
        url = reverse("admin:agent_access_proposedbatch_changelist")
        client.post(
            url,
            {
                "action": "delete_selected",
                "_selected_action": [str(batch.pk)],
            },
        )
        assert ProposedBatch.objects.filter(pk=batch.pk).exists()

    # --- Inline permissions ---

    @pytest.mark.parametrize(
        "batch_fixture",
        ["confirmed_batch", "discarded_batch", "reversed_batch"],
    )
    def test_inline_readonly_when_batch_not_pending(
        self, site_admin, login, batch_fixture, request, character, item
    ):
        """ProposedLineInline has no add/change/delete when batch is not pending."""
        client = login(site_admin)
        batch = request.getfixturevalue(batch_fixture)
        ProposedLine.objects.create(
            batch=batch, character=character, item=item, quantity=1, coins=100, date="2024-01-15"
        )
        url = reverse("admin:agent_access_proposedbatch_change", args=[batch.pk])
        response = client.get(url)
        content = response.content.decode()
        assert 'name="lines-0-quantity"' not in content

    def test_inline_editable_when_batch_pending(
        self, site_admin, login, pending_batch, character, item
    ):
        """ProposedLineInline allows edits when batch is pending."""
        ProposedLine.objects.create(
            batch=pending_batch,
            character=character,
            item=item,
            quantity=1,
            coins=100,
            date="2024-01-15",
        )
        client = login(site_admin)
        url = reverse("admin:agent_access_proposedbatch_change", args=[pending_batch.pk])
        response = client.get(url)
        content = response.content.decode()
        assert 'name="lines-0-quantity"' in content


@pytest.mark.django_db
class TestProposedItemAdminSafety:
    """Safety tests for ProposedItemAdmin."""

    @pytest.fixture
    def pending_item(self, club, batch):
        return ProposedItem.objects.create(club=club, name="Pending Item", batch=batch)

    @pytest.fixture
    def approved_item_model(self, club):
        return Item.objects.create(club=club, name="Approved Item Model", value_cp=100)

    @pytest.fixture
    def approved_proposed_item(self, club, batch, approved_item_model):
        item = ProposedItem.objects.create(club=club, name="Approved Item", batch=batch)
        item.status = ProposedItem.Status.APPROVED
        item.approved_item = approved_item_model
        item.save()
        return item

    @pytest.fixture
    def rejected_item(self, club, batch):
        item = ProposedItem.objects.create(club=club, name="Rejected Item", batch=batch)
        item.status = ProposedItem.Status.REJECTED
        item.save()
        return item

    # --- Changelist and change form load ---

    @pytest.mark.parametrize(
        "item_fixture",
        ["pending_item", "approved_proposed_item", "rejected_item"],
    )
    def test_changelist_loads(self, site_admin, login, item_fixture, request):
        client = login(site_admin)
        url = reverse("admin:agent_access_proposeditem_changelist")
        response = client.get(url)
        assert response.status_code == 200

    @pytest.mark.parametrize(
        "item_fixture",
        ["pending_item", "approved_proposed_item", "rejected_item"],
    )
    def test_change_form_loads(self, site_admin, login, item_fixture, request):
        client = login(site_admin)
        item = request.getfixturevalue(item_fixture)
        url = reverse("admin:agent_access_proposeditem_change", args=[item.pk])
        response = client.get(url)
        assert response.status_code == 200

    # --- Read-only fields on existing rows ---

    @pytest.mark.parametrize(
        "item_fixture",
        ["approved_proposed_item", "rejected_item"],
    )
    def test_status_readonly_on_existing(self, site_admin, login, item_fixture, request):
        client = login(site_admin)
        item = request.getfixturevalue(item_fixture)
        url = reverse("admin:agent_access_proposeditem_change", args=[item.pk])
        response = client.get(url)
        content = response.content.decode()
        assert 'name="status"' not in content

    def test_status_editable_on_add(self, site_admin, login):
        client = login(site_admin)
        url = reverse("admin:agent_access_proposeditem_add")
        response = client.get(url)
        content = response.content.decode()
        assert 'name="status"' in content

    @pytest.mark.parametrize(
        "item_fixture",
        ["approved_proposed_item", "rejected_item"],
    )
    def test_approved_item_readonly_on_existing(self, site_admin, login, item_fixture, request):
        client = login(site_admin)
        item = request.getfixturevalue(item_fixture)
        url = reverse("admin:agent_access_proposeditem_change", args=[item.pk])
        response = client.get(url)
        content = response.content.decode()
        assert 'name="approved_item"' not in content

    # --- POST does not change status/approved_item ---

    @pytest.mark.parametrize(
        "item_fixture",
        ["approved_proposed_item", "rejected_item"],
    )
    def test_post_does_not_change_status_or_approved_item(
        self, site_admin, login, item_fixture, request, approved_item_model
    ):
        client = login(site_admin)
        item = request.getfixturevalue(item_fixture)
        original_status = item.status
        original_approved = item.approved_item
        url = reverse("admin:agent_access_proposeditem_change", args=[item.pk])
        response = client.post(
            url,
            {
                "club": item.club.pk,
                "name": "Updated Name",
                "description": "",
                "traits": "",
                "details": "",
                "gm_details": "",
                "value_cp": "0",
                "status": "pending",
                "approved_item": approved_item_model.pk,
                "batch": item.batch.pk if item.batch else "",
                "connection": "",
            },
        )
        assert response.status_code == 302
        item.refresh_from_db()
        assert item.status == original_status
        assert item.approved_item == original_approved
        assert item.name == "Updated Name"

    # --- Delete permission ---

    def _make_admin_request(self, rf, site_admin):
        request = rf.get("/admin/")
        request.user = site_admin
        return request

    def test_has_delete_permission_pending(self, site_admin, rf, pending_item):
        from agent_access.admin import ProposedItemAdmin

        admin = ProposedItemAdmin(ProposedItem, site_admin)
        request = self._make_admin_request(rf, site_admin)
        assert admin.has_delete_permission(request, pending_item) is True

    @pytest.mark.parametrize(
        "item_fixture",
        ["approved_proposed_item", "rejected_item"],
    )
    def test_has_delete_permission_non_pending(self, site_admin, rf, item_fixture, request):
        from agent_access.admin import ProposedItemAdmin

        admin = ProposedItemAdmin(ProposedItem, site_admin)
        item = request.getfixturevalue(item_fixture)
        request_obj = self._make_admin_request(rf, site_admin)
        assert admin.has_delete_permission(request_obj, item) is False

    def test_has_delete_permission_none_obj(self, site_admin, rf):
        from agent_access.admin import ProposedItemAdmin

        admin = ProposedItemAdmin(ProposedItem, site_admin)
        request = self._make_admin_request(rf, site_admin)
        assert admin.has_delete_permission(request, None) is True

    @pytest.mark.parametrize(
        "item_fixture",
        ["approved_proposed_item", "rejected_item"],
    )
    def test_delete_blocked_for_non_pending(self, site_admin, login, item_fixture, request):
        client = login(site_admin)
        item = request.getfixturevalue(item_fixture)
        url = reverse("admin:agent_access_proposeditem_delete", args=[item.pk])
        response = client.post(url, {"post": "yes"})
        assert response.status_code in (200, 403)
        assert ProposedItem.objects.filter(pk=item.pk).exists()

    def test_delete_allowed_for_pending(self, site_admin, login, pending_item):
        client = login(site_admin)
        url = reverse("admin:agent_access_proposeditem_delete", args=[pending_item.pk])
        response = client.post(url, {"post": "yes"})
        assert response.status_code == 302
        assert not ProposedItem.objects.filter(pk=pending_item.pk).exists()


@pytest.mark.django_db
class TestProposedChangeAdminSafety:
    """Safety tests for ProposedChangeAdmin."""

    @pytest.fixture
    def pending_change(self, club, connection):
        from agent_access.models import ProposedChange

        return ProposedChange.objects.create(
            club=club,
            connection=connection,
            kind="test_kind",
            payload={"test": "data"},
            note="Test change",
        )

    @pytest.fixture
    def approved_change(self, club, connection, user):
        from agent_access.models import ProposedChange

        change = ProposedChange.objects.create(
            club=club,
            connection=connection,
            kind="test_kind",
            payload={"test": "data"},
            note="Test change",
        )
        change.status = ProposedChange.Status.APPROVED
        change.approved_by = user
        change.save()
        return change

    @pytest.fixture
    def rejected_change(self, club, connection, user):
        from agent_access.models import ProposedChange

        change = ProposedChange.objects.create(
            club=club,
            connection=connection,
            kind="test_kind",
            payload={"test": "data"},
            note="Test change",
        )
        change.status = ProposedChange.Status.REJECTED
        change.rejected_by = user
        change.save()
        return change

    @pytest.fixture
    def reversed_change(self, club, connection, user):
        from agent_access.models import ProposedChange

        change = ProposedChange.objects.create(
            club=club,
            connection=connection,
            kind="test_kind",
            payload={"test": "data"},
            note="Test change",
        )
        change.status = ProposedChange.Status.REVERSED
        change.reversed_by = user
        change.save()
        return change

    # --- Changelist and change form load ---

    @pytest.mark.parametrize(
        "change_fixture",
        ["pending_change", "approved_change", "rejected_change", "reversed_change"],
    )
    def test_changelist_loads(self, site_admin, login, change_fixture, request):
        client = login(site_admin)
        url = reverse("admin:agent_access_proposedchange_changelist")
        response = client.get(url)
        assert response.status_code == 200

    @pytest.mark.parametrize(
        "change_fixture",
        ["pending_change", "approved_change", "rejected_change", "reversed_change"],
    )
    def test_change_form_loads(self, site_admin, login, change_fixture, request):
        client = login(site_admin)
        change = request.getfixturevalue(change_fixture)
        url = reverse("admin:agent_access_proposedchange_change", args=[change.pk])
        response = client.get(url)
        assert response.status_code == 200

    # --- Read-only fields on existing rows ---

    @pytest.mark.parametrize(
        "change_fixture",
        ["approved_change", "rejected_change", "reversed_change"],
    )
    def test_status_readonly_on_existing(self, site_admin, login, change_fixture, request):
        client = login(site_admin)
        change = request.getfixturevalue(change_fixture)
        url = reverse("admin:agent_access_proposedchange_change", args=[change.pk])
        response = client.get(url)
        content = response.content.decode()
        assert 'name="status"' not in content

    def test_status_editable_on_add(self, site_admin, login):
        client = login(site_admin)
        url = reverse("admin:agent_access_proposedchange_add")
        response = client.get(url)
        content = response.content.decode()
        assert 'name="status"' in content

    @pytest.mark.parametrize(
        "change_fixture",
        ["approved_change", "rejected_change", "reversed_change"],
    )
    def test_decision_fields_readonly_on_existing(self, site_admin, login, change_fixture, request):
        client = login(site_admin)
        change = request.getfixturevalue(change_fixture)
        url = reverse("admin:agent_access_proposedchange_change", args=[change.pk])
        response = client.get(url)
        content = response.content.decode()
        assert 'name="approved_by"' not in content
        assert 'name="rejected_by"' not in content
        assert 'name="reversed_by"' not in content

    # --- POST does not change status/decision fields ---

    @pytest.mark.parametrize(
        "change_fixture",
        ["approved_change", "rejected_change", "reversed_change"],
    )
    def test_post_does_not_change_status_or_decision_fields(
        self, site_admin, login, change_fixture, request, user
    ):
        client = login(site_admin)
        change = request.getfixturevalue(change_fixture)
        original_status = change.status
        original_approved = change.approved_by
        original_rejected = change.rejected_by
        original_reversed = change.reversed_by
        url = reverse("admin:agent_access_proposedchange_change", args=[change.pk])
        import json

        response = client.post(
            url,
            {
                "club": change.club.pk,
                "connection": change.connection.pk,
                "kind": change.kind,
                "payload": json.dumps(change.payload),
                "before": json.dumps(change.before),
                "applied": json.dumps(change.applied),
                "note": "Updated note",
                "status": "pending",
                "approved_by": user.pk,
                "rejected_by": user.pk,
                "reversed_by": user.pk,
                "idempotency_key": change.idempotency_key,
                "revision": change.revision,
            },
        )
        assert response.status_code == 302
        change.refresh_from_db()
        assert change.status == original_status
        assert change.approved_by == original_approved
        assert change.rejected_by == original_rejected
        assert change.reversed_by == original_reversed
        assert change.note == "Updated note"

    # --- Delete permission ---

    def _make_admin_request(self, rf, site_admin):
        request = rf.get("/admin/")
        request.user = site_admin
        return request

    def test_has_delete_permission_pending(self, site_admin, rf, pending_change):
        from agent_access.admin import ProposedChangeAdmin

        admin = ProposedChangeAdmin(ProposedChange, site_admin)
        request = self._make_admin_request(rf, site_admin)
        assert admin.has_delete_permission(request, pending_change) is True

    @pytest.mark.parametrize(
        "change_fixture",
        ["approved_change", "rejected_change", "reversed_change"],
    )
    def test_has_delete_permission_non_pending(self, site_admin, rf, change_fixture, request):
        from agent_access.admin import ProposedChangeAdmin

        admin = ProposedChangeAdmin(ProposedChange, site_admin)
        change = request.getfixturevalue(change_fixture)
        request_obj = self._make_admin_request(rf, site_admin)
        assert admin.has_delete_permission(request_obj, change) is False

    def test_has_delete_permission_none_obj(self, site_admin, rf):
        from agent_access.admin import ProposedChangeAdmin

        admin = ProposedChangeAdmin(ProposedChange, site_admin)
        request = self._make_admin_request(rf, site_admin)
        assert admin.has_delete_permission(request, None) is True

    @pytest.mark.parametrize(
        "change_fixture",
        ["approved_change", "rejected_change", "reversed_change"],
    )
    def test_delete_blocked_for_non_pending(self, site_admin, login, change_fixture, request):
        client = login(site_admin)
        change = request.getfixturevalue(change_fixture)
        url = reverse("admin:agent_access_proposedchange_delete", args=[change.pk])
        response = client.post(url, {"post": "yes"})
        assert response.status_code in (200, 403)
        assert ProposedChange.objects.filter(pk=change.pk).exists()

    def test_delete_allowed_for_pending(self, site_admin, login, pending_change):
        client = login(site_admin)
        url = reverse("admin:agent_access_proposedchange_delete", args=[pending_change.pk])
        response = client.post(url, {"post": "yes"})
        assert response.status_code == 302
        assert not ProposedChange.objects.filter(pk=pending_change.pk).exists()
