"""Tests for the change review page: edits, reject reason, original/edits/approved, preview."""

import pytest
from django.urls import reverse

from agent_access.change_kinds import _KINDS
from agent_access.change_kinds.base import ChangeInvalid, ChangeNotApplicable, DiffRow
from agent_access.models import ProposedChange, TokenAuditLog
from agent_access.services.changes import approve, edit, propose, reject
from downtime.models import DowntimeAction
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.django_db]


class FakeKind:
    """A fake change kind for view tests."""

    key = "fake"
    label = "Fake change"

    @staticmethod
    def validate(club, raw):
        return {"name": raw.get("name", "Fake"), "description": raw.get("description", "")}

    @staticmethod
    def snapshot(club, cleaned):
        return {}

    @staticmethod
    def apply(change, actor):
        return change.club

    @staticmethod
    def undo(change, actor):
        pass

    @staticmethod
    def diff(change):
        return [
            DiffRow(label="Name", before="", after=change.effective_payload.get("name", "")),
            DiffRow(
                label="Description",
                before="",
                after=change.effective_payload.get("description", ""),
            ),
        ]


@pytest.fixture
def fake_kind(monkeypatch):
    monkeypatch.setitem(_KINDS, "fake", FakeKind)


@pytest.fixture
def make_fake_change(club_admin, club, gm_connection, fake_kind):
    """Create a pending fake change for club_admin's club."""

    def _make(status="pending", name="Test Shop", payload=None, parent=None, **kw):
        if payload is None:
            payload = {"name": name, "description": ""}
        conn, _ = gm_connection
        return ProposedChange.objects.create(
            club=club,
            connection=conn,
            kind="fake",
            payload=payload,
            status=status,
            parent=parent,
            **kw,
        )

    return _make


# ---------------------------------------------------------------------------
# Service: edit
# ---------------------------------------------------------------------------


def test_edit_saved_next_to_original(club_admin, club, gm_connection, fake_kind):
    """Edit stored in edited_payload; original payload unchanged."""
    conn, _ = gm_connection
    payload = {"name": "Original", "description": "old"}
    change, _ = propose(conn, "fake", payload)
    edited = {"name": "Edited", "description": "new"}

    result = edit(change, club_admin, edited)

    change.refresh_from_db()
    assert result.edited_payload == edited
    assert change.edited_payload == edited
    assert change.payload == payload  # original untouched
    assert change.effective_payload == edited


def test_edit_equal_to_original_stores_none(club_admin, club, gm_connection, fake_kind):
    """An edit equal to the original clears edited_payload (None)."""
    conn, _ = gm_connection
    payload = {"name": "Same", "description": ""}
    change, _ = propose(conn, "fake", payload)

    edit(change, club_admin, payload)

    change.refresh_from_db()
    assert change.edited_payload is None
    assert change.effective_payload == payload


def test_edit_invalid_leaves_pending(club_admin, club, gm_connection, fake_kind):
    """Invalid edit leaves the change pending and raises ChangeInvalid with errors."""
    conn, _ = gm_connection
    change, _ = propose(conn, "fake", {"name": "Original", "description": ""})

    class BadKind:
        key = "bad"
        label = "Bad"

        @staticmethod
        def validate(club, raw):
            raise ChangeInvalid("Nope", errors={"name": "Taken"})

        @staticmethod
        def snapshot(club, cleaned):
            return {}

        @staticmethod
        def apply(change, actor):
            return change.club

        @staticmethod
        def undo(change, actor):
            pass

        @staticmethod
        def diff(change):
            return []

    _KINDS["bad"] = BadKind
    try:
        change.kind = "bad"
        change.save(update_fields=["kind"])
        with pytest.raises(ChangeInvalid) as exc:
            edit(change, club_admin, {"name": "Taken"})
        assert exc.value.errors == {"name": "Taken"}
        change.refresh_from_db()
        assert change.status == ProposedChange.Status.PENDING
        assert change.edited_payload is None
    finally:
        del _KINDS["bad"]


def test_edit_decided_change_refused(club_admin, club, gm_connection, fake_kind):
    """Editing an approved or rejected change is refused."""
    conn, _ = gm_connection
    for status in ("approved", "rejected"):
        change, _ = propose(conn, "fake", {"name": "X", "description": ""})
        change.status = status
        change.save(update_fields=["status"])
        with pytest.raises(ChangeNotApplicable):
            edit(change, club_admin, {"name": "Y", "description": ""})
        change.refresh_from_db()
        assert change.status == status
        assert change.edited_payload is None


# ---------------------------------------------------------------------------
# Service: approve with edits (atomic)
# ---------------------------------------------------------------------------


def test_approve_uses_edited_payload(club_admin, club, gm_connection):
    """Approving with edits creates the action from the edited payload."""
    conn, _ = gm_connection
    payload = {
        "name": "Original action",
        "description": "original",
        "cost": 1,
        "start_date": None,
        "end_date": None,
        "entries": [],
        "building": "inn",
    }
    change, _ = propose(conn, "downtime_action_create", payload)

    edited = {
        "name": "Edited action",
        "description": "edited",
        "cost": 2,
        "start_date": None,
        "end_date": None,
        "entries": [],
    }
    approve(change, club_admin, edited_raw=edited)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    assert change.edited_payload == edited
    assert change.payload == payload  # original untouched
    action = DowntimeAction.objects.get(club=club, name="Edited action")
    assert action.description == "edited"
    assert action.cost == 2


def test_approve_with_edited_entries_applies_edited_table(club_admin, club, gm_connection):
    """Approving with edited reward table applies the edited entries, not the original."""
    conn, _ = gm_connection
    payload = {
        "name": "Original action",
        "description": "original",
        "cost": 1,
        "start_date": None,
        "end_date": None,
        "entries": [{"label": "Original", "weight": 1, "coins": 0, "items": []}],
    }
    change, _ = propose(conn, "downtime_action_create", payload)

    edited = {
        "name": "Edited action",
        "description": "edited",
        "cost": 2,
        "start_date": None,
        "end_date": None,
        "entries": [{"label": "Edited", "weight": 3, "coins": 100, "items": []}],
    }
    approve(change, club_admin, edited_raw=edited)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    action = DowntimeAction.objects.get(club=club, name="Edited action")
    assert action.entries.count() == 1
    entry = action.entries.get()
    assert entry.label == "Edited"
    assert entry.weight == 3
    assert entry.coins == 100


def test_approve_with_invalid_edit_stays_pending(club_admin, club, gm_connection):
    """Approve-with-edits with an invalid edit leaves the change pending."""
    conn, _ = gm_connection
    change, _ = propose(
        conn,
        "downtime_action_create",
        {
            "name": "Original action",
            "description": "original",
            "cost": 1,
            "start_date": None,
            "end_date": None,
        },
    )
    # Clash with an existing active action
    DowntimeAction.objects.create(
        club=club, name="Taken action", description="x", cost=1, start_date=None, end_date=None
    )

    from agent_access.change_kinds.base import ChangeInvalid as CI

    with pytest.raises(CI):
        approve(
            change,
            club_admin,
            edited_raw={"name": "Taken action", "description": "x", "cost": 1},
        )

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    assert change.edited_payload is None
    assert DowntimeAction.objects.filter(club=club, name="Edited action").count() == 0


# ---------------------------------------------------------------------------
# Service: reject with reason
# ---------------------------------------------------------------------------


def test_reject_saves_reason(club_admin, club, gm_connection, fake_kind):
    """Reject saves the reason to decision_note and audits it."""
    conn, _ = gm_connection
    change, _ = propose(conn, "fake", {"name": "X", "description": ""})

    reject(change, club_admin, reason="Not now")

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REJECTED
    assert change.decision_note == "Not now"
    assert (
        TokenAuditLog.objects.filter(
            connection=change.connection, action=TokenAuditLog.Action.REJECT
        )
        .latest("timestamp")
        .metadata.get("reason")
        == "Not now"
    )


def test_reject_without_reason(club_admin, club, gm_connection, fake_kind):
    """Reject without a reason stores an empty decision_note."""
    conn, _ = gm_connection
    change, _ = propose(conn, "fake", {"name": "X", "description": ""})

    reject(change, club_admin)

    change.refresh_from_db()
    assert change.decision_note == ""


def test_reject_reason_capped(club_admin, club, gm_connection, fake_kind):
    """Over-long reject reason is capped at MAX_NOTE (2000)."""
    conn, _ = gm_connection
    change, _ = propose(conn, "fake", {"name": "X", "description": ""})
    long = "x" * 3000

    reject(change, club_admin, reason=long)

    change.refresh_from_db()
    assert change.decision_note == "x" * 2000


# ---------------------------------------------------------------------------
# Views: edit
# ---------------------------------------------------------------------------


def test_edit_view_saves_and_shows_on_detail(club_admin, club, login, make_fake_change):
    """Save edits via the edit view; detail shows original and edits columns."""
    change = make_fake_change(name="Original", payload={"name": "Original", "description": "o"})
    client = login(club_admin)
    url = reverse("agent_access:change_edit", args=[club.slug, change.pk])
    response = client.post(
        url,
        {"field_name": "Edited", "field_description": "n"},
    )
    assert response.status_code == 302

    change.refresh_from_db()
    assert change.edited_payload == {"name": "Edited", "description": "n"}
    assert change.payload == {"name": "Original", "description": "o"}

    detail = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = detail.content.decode()
    assert "Original" in content
    assert "Edited" in content


def test_edit_view_invalid_shows_errors(club_admin, club, login, make_fake_change):
    """Invalid edit re-renders the detail with validation errors."""
    change = make_fake_change()
    client = login(club_admin)
    url = reverse("agent_access:change_edit", args=[club.slug, change.pk])

    class BadKind:
        key = "bad2"
        label = "Bad2"

        @staticmethod
        def validate(club, raw):
            raise ChangeInvalid("Nope", errors={"name": "Taken"})

        @staticmethod
        def snapshot(club, cleaned):
            return {}

        @staticmethod
        def apply(change, actor):
            return change.club

        @staticmethod
        def undo(change, actor):
            pass

        @staticmethod
        def diff(change):
            return []

    _KINDS["bad2"] = BadKind
    try:
        change.kind = "bad2"
        change.save(update_fields=["kind"])
        response = client.post(url, {"field_name": "Taken", "field_description": ""})
        assert response.status_code == 200
        content = response.content.decode()
        assert "Taken" in content
        change.refresh_from_db()
        assert change.status == ProposedChange.Status.PENDING
        assert change.edited_payload is None
    finally:
        del _KINDS["bad2"]


def test_edit_view_decided_refused(club_admin, club, login, make_fake_change):
    """Editing a decided change is refused and redirected."""
    change = make_fake_change(status="approved")
    client = login(club_admin)
    url = reverse("agent_access:change_edit", args=[club.slug, change.pk])
    response = client.post(url, {"field_name": "X", "field_description": ""})
    assert response.status_code == 302
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    assert change.edited_payload is None


def test_edit_view_gm_403(game_master, club, login, make_fake_change):
    """Game master gets 403 on the edit view."""
    change = make_fake_change()
    client = login(game_master)
    url = reverse("agent_access:change_edit", args=[club.slug, change.pk])
    response = client.post(url, {"field_name": "X", "field_description": ""})
    assert response.status_code == 403


def test_edit_view_player_403(player, club, login, make_fake_change):
    """Player gets 403 on the edit view."""
    change = make_fake_change()
    client = login(player)
    url = reverse("agent_access:change_edit", args=[club.slug, change.pk])
    response = client.post(url, {"field_name": "X", "field_description": ""})
    assert response.status_code == 403


def test_edit_bundle_parent_not_editable(club_admin, club, login, gm_connection, make_fake_change):
    """Bundle parents cannot be edited; children can."""
    conn, _ = gm_connection
    parent = ProposedChange.objects.create(
        club=club, connection=conn, kind="fake", payload={"name": "Parent"}, status="pending"
    )
    child = make_fake_change(name="Child", parent=parent)
    client = login(club_admin)
    url = reverse("agent_access:change_edit", args=[club.slug, parent.pk])
    response = client.post(url, {"field_name": "X", "field_description": ""})
    assert response.status_code == 302
    parent.refresh_from_db()
    assert parent.edited_payload is None
    # Child is editable
    child_url = reverse("agent_access:change_edit", args=[club.slug, child.pk])
    response = client.post(child_url, {"field_name": "Edited Child", "field_description": ""})
    assert response.status_code == 302
    child.refresh_from_db()
    assert child.edited_payload == {"name": "Edited Child", "description": ""}


# ---------------------------------------------------------------------------
# Views: approve / reject
# ---------------------------------------------------------------------------


def test_approve_view_with_edits(club_admin, club, login, make_fake_change):
    """Approve button submits the form edits (approve-with-edits)."""
    change = make_fake_change(payload={"name": "Original", "description": "o"})
    client = login(club_admin)
    url = reverse("agent_access:change_approve", args=[club.slug, change.pk])
    response = client.post(
        url,
        {"revision": change.revision, "field_name": "Edited", "field_description": "n"},
        follow=True,
    )
    assert response.status_code == 200
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    assert change.edited_payload == {"name": "Edited", "description": "n"}


def test_reject_view_with_reason(club_admin, club, login, make_fake_change):
    """Reject with a reason saves decision_note."""
    change = make_fake_change()
    client = login(club_admin)
    url = reverse("agent_access:change_reject", args=[club.slug, change.pk])
    response = client.post(url, {"reason": "No thanks"}, follow=True)
    assert response.status_code == 200
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REJECTED
    assert change.decision_note == "No thanks"


def test_reject_view_without_reason(club_admin, club, login, make_fake_change):
    """Reject without a reason is allowed."""
    change = make_fake_change()
    client = login(club_admin)
    url = reverse("agent_access:change_reject", args=[club.slug, change.pk])
    response = client.post(url, {}, follow=True)
    assert response.status_code == 200
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REJECTED
    assert change.decision_note == ""


# ---------------------------------------------------------------------------
# Views: list hides children and supports kind filter
# ---------------------------------------------------------------------------


def test_list_hides_children(club_admin, club, login, gm_connection):
    """List shows top-level rows only; children are hidden."""
    conn, _ = gm_connection
    parent = ProposedChange.objects.create(
        club=club, connection=conn, kind="fake", payload={"name": "Parent"}, status="pending"
    )
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="fake",
        payload={"name": "Child"},
        status="pending",
        parent=parent,
    )
    client = login(club_admin)
    url = reverse("agent_access:changes", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 200
    content = strip_tokens(response.content.decode())
    assert "Parent" in content
    assert "Child" not in content


def test_list_kind_filter(club_admin, club, login, gm_connection, make_fake_change):
    """?kind= filter works; label shown instead of raw key."""
    conn, _ = gm_connection
    make_fake_change(name="A", payload={"name": "A", "description": ""})
    client = login(club_admin)
    url = reverse("agent_access:changes", args=[club.slug])
    response = client.get(url, {"kind": "fake"})
    assert response.status_code == 200
    content = response.content.decode()
    assert "A" in content
    assert "Fake change" in content


def test_list_counts_exclude_children(club_admin, club, gm_connection):
    """pending_changes provider counts top-level only."""
    from django.test import RequestFactory

    from agent_access.approvals import pending_changes

    conn, _ = gm_connection
    ProposedChange.objects.create(
        club=club, connection=conn, kind="fake", payload={"name": "P"}, status="pending"
    )
    parent = ProposedChange.objects.create(
        club=club, connection=conn, kind="fake", payload={"name": "Parent"}, status="pending"
    )
    ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="fake",
        payload={"name": "Child"},
        status="pending",
        parent=parent,
    )
    request = RequestFactory().get("/")
    request.user = club_admin
    request.club = club
    request.membership = club_admin.memberships.filter(club=club).first()
    result = pending_changes(request)
    assert result is not None
    assert result[1] == 2  # top-level only


# ---------------------------------------------------------------------------
# Detail: original / edits / approved columns and preview
# ---------------------------------------------------------------------------


def test_detail_shows_original_edits_approved(club_admin, club, login, make_fake_change):
    """Detail shows original, edits, and approved columns once approved."""
    change = make_fake_change(
        payload={"name": "Original", "description": "o"},
    )
    client = login(club_admin)
    client.post(
        reverse("agent_access:change_edit", args=[club.slug, change.pk]),
        {"field_name": "Edited", "field_description": "n"},
    )
    client.post(
        reverse("agent_access:change_approve", args=[club.slug, change.pk]),
        {"revision": change.revision, "field_name": "Edited", "field_description": "n"},
    )
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED

    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = response.content.decode()
    assert "Original" in content
    assert "Edited" in content


def test_detail_preview_downtime_action(club_admin, club, login, gm_connection):
    """Preview renders for a downtime action change."""
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="downtime_action_create",
        payload={
            "name": "Bakery shift",
            "description": "Knead dough.",
            "cost": 1,
            "start_date": None,
            "end_date": None,
            "entries": [
                {"label": "Coins", "weight": 1, "reward": {"coins": 10}},
                {"label": "Nothing", "weight": 1, "reward": {}},
            ],
        },
        status="pending",
    )
    client = login(club_admin)
    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = response.content.decode()
    assert "Bakery shift" in content
    assert "50%" in content
    assert "No rewards yet" not in content


def test_detail_preview_no_rewards_warning(club_admin, club, login, gm_connection):
    """Preview warns when a downtime action has no reward entries."""
    conn, _ = gm_connection
    change, _ = propose(
        conn,
        "downtime_action_create",
        {
            "name": "Empty action",
            "description": "x",
            "cost": 1,
            "start_date": None,
            "end_date": None,
        },
    )
    client = login(club_admin)
    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = response.content.decode()
    assert "No rewards yet" in content


def test_no_change_payload_in_change_kinds():
    """Guard: no change kind reads change.payload directly (all use effective_payload)."""
    from pathlib import Path

    kind_dir = Path(__file__).resolve().parent.parent / "change_kinds"
    for py in kind_dir.glob("*.py"):
        text = py.read_text()
        assert "change.payload" not in text, (
            f"{py.name} reads change.payload; use effective_payload"
        )


def test_detail_unknown_kind_read_only(club_admin, club, login, gm_connection):
    """Unknown kind stays read-only JSON; no edit form."""
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="unknown_kind",
        payload={"name": "Hidden Shop"},
        status="pending",
    )
    client = login(club_admin)
    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    content = response.content.decode()
    assert "Hidden Shop" in content
    assert "Save edits" not in content


@pytest.mark.story("A91")
def test_detail_preview_shows_entry_flavour(club_admin, club, login, gm_connection):
    conn, _ = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="downtime_action_create",
        payload={
            "name": "Bakery shift",
            "cost": 1,
            "entries": [{"label": "Coins", "weight": 1, "coins": 10, "flavour": "Warm bread."}],
        },
        status="pending",
    )
    client = login(club_admin)
    response = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    assert "Warm bread." in response.content.decode()
