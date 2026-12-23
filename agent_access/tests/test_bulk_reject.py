"""Tests for bulk reject service, view and result block (A122)."""

import pytest
from django.urls import reverse

from accounts.models import Membership, User
from agent_access.models import ProposedChange, TokenAuditLog
from agent_access.services.bulk import (
    BULK_APPROVE_LIMIT,
    BulkLimitExceeded,
    BulkResult,
    bulk_reject,
)
from agent_access.tokens import create_token

pytestmark = pytest.mark.story("A122")


@pytest.fixture
def club_admin_user(club):
    user = User.objects.create_user("admin@example.com", password="pw", display_name="Admin")
    Membership.objects.create(user=user, club=club, is_club_admin=True)
    return user


@pytest.fixture
def club_admin(club_admin_user, login):
    return login(club_admin_user)


@pytest.fixture
def player(club, login):
    user = User.objects.create_user("player@example.com", password="pw", display_name="Player")
    Membership.objects.create(user=user, club=club)
    return login(user)


@pytest.fixture
def game_master_client(club, login):
    user = User.objects.create_user("gm@example.com", password="pw", display_name="GM")
    Membership.objects.create(user=user, club=club, is_game_master=True)
    return login(user)


@pytest.fixture
def gm_connection(club):
    user = User.objects.create_user("gm2@example.com", password="pw", display_name="GM Two")
    Membership.objects.create(user=user, club=club, is_game_master=True)
    conn, _ = create_token(user, club, "Test agent")
    return conn


def _make(club, conn, name="Cart", **kw):
    return ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload={"name": name},
        status=kw.pop("status", ProposedChange.Status.PENDING),
        **kw,
    )


@pytest.fixture
def two_pending(club, gm_connection):
    return [_make(club, gm_connection, "A"), _make(club, gm_connection, "B")]


def _url(club):
    return reverse("agent_access:change_bulk_reject", args=[club.slug])


def test_rejects_all_with_reason_and_audit(club, club_admin_user, two_pending):
    result = bulk_reject(club, [c.pk for c in two_pending], club_admin_user, reason="no")
    assert result.action == "reject"
    assert len(result.approved) == 2
    assert result.refused == []
    for c in two_pending:
        c.refresh_from_db()
        assert c.status == ProposedChange.Status.REJECTED
        assert c.rejected_by == club_admin_user
        assert c.decision_note == "no"
        entries = TokenAuditLog.objects.filter(action=TokenAuditLog.Action.REJECT)
        assert sum(e.metadata["proposed_change_id"] == c.pk for e in entries) == 1


def test_blank_reason_works(club, club_admin_user, two_pending):
    result = bulk_reject(club, [two_pending[0].pk], club_admin_user)
    assert len(result.approved) == 1


def test_bundle_children_rejected(club, club_admin_user, gm_connection):
    parent = _make(club, gm_connection, "P")
    child = _make(club, gm_connection, "C", parent=parent)
    bulk_reject(club, [parent.pk], club_admin_user, reason="x")
    child.refresh_from_db()
    assert child.status == ProposedChange.Status.REJECTED


def test_refusals_do_not_stop_others(club, other_club, club_admin_user, gm_connection, two_pending):
    decided = _make(club, gm_connection, "D", status=ProposedChange.Status.APPROVED)
    child = _make(club, gm_connection, "K", parent=two_pending[1])
    other_conn = User.objects.create_user("o@example.com", password="pw", display_name="O")
    Membership.objects.create(user=other_conn, club=other_club, is_game_master=True)
    oconn, _ = create_token(other_conn, other_club, "Other")
    foreign = _make(other_club, oconn, "F")
    ids = [two_pending[0].pk, decided.pk, child.pk, foreign.pk, "abc"]
    result = bulk_reject(club, ids, club_admin_user)
    assert [r.pk for r in result.approved] == [two_pending[0].pk]
    reasons = {r.pk: r.reason for r in result.refused}
    assert reasons[decided.pk] == "Already approved"
    assert reasons[child.pk] == "Not a top-level proposal"
    assert reasons[foreign.pk] == "Not in this club"
    assert reasons[None] == "Not a valid proposal id"
    for c in (decided, child, foreign):
        before = c.status
        c.refresh_from_db()
        assert c.status == before
        assert c.status != ProposedChange.Status.REJECTED


def test_duplicates_count_once(club, club_admin_user, two_pending):
    pk = two_pending[0].pk
    result = bulk_reject(club, [pk, str(pk)], club_admin_user)
    assert len(result.approved) == 1
    assert result.refused == []


def test_limit(club, club_admin_user, gm_connection):
    changes = [_make(club, gm_connection, f"S{i}") for i in range(BULK_APPROVE_LIMIT + 1)]
    with pytest.raises(BulkLimitExceeded):
        bulk_reject(club, [c.pk for c in changes], club_admin_user)
    assert not ProposedChange.objects.filter(status=ProposedChange.Status.REJECTED).exists()
    result = bulk_reject(club, [c.pk for c in changes[:BULK_APPROVE_LIMIT]], club_admin_user)
    assert len(result.approved) == BULK_APPROVE_LIMIT


def test_view_rejects_and_list_shows_result(club, club_admin, two_pending):
    resp = club_admin.post(_url(club), {"change_ids": [c.pk for c in two_pending], "reason": "no"})
    assert resp.status_code == 302
    page = club_admin.get(reverse("agent_access:changes", args=[club.slug]))
    assert "2 proposals rejected" in page.content.decode()


def test_view_shows_refusals(club, club_admin, gm_connection):
    decided = _make(club, gm_connection, "D", status=ProposedChange.Status.APPROVED)
    club_admin.post(_url(club), {"change_ids": [decided.pk]})
    html = club_admin.get(reverse("agent_access:changes", args=[club.slug])).content.decode()
    assert "None were rejected" in html
    assert "Already approved" in html


def test_view_limit_error(club, club_admin, gm_connection):
    changes = [_make(club, gm_connection, f"S{i}") for i in range(BULK_APPROVE_LIMIT + 1)]
    resp = club_admin.post(_url(club), {"change_ids": [c.pk for c in changes]}, follow=True)
    assert "Reject at most 50 at a time. None were rejected." in resp.content.decode()


def test_view_no_ids(club, club_admin):
    resp = club_admin.post(_url(club), follow=True)
    assert "Tick at least one proposal." in resp.content.decode()


def test_permissions(club, client, player, game_master_client, club_admin):
    assert player.post(_url(club)).status_code == 403
    assert game_master_client.post(_url(club)).status_code == 403
    assert client.post(_url(club)).status_code == 302
    assert "login" in client.post(_url(club))["Location"]
    assert club_admin.get(_url(club)).status_code == 405


def test_old_session_value_shows_approve_words(club, club_admin, two_pending):
    session = club_admin.session
    session["wm_bulk_approve_result"] = {
        "approved": [{"pk": two_pending[0].pk, "kind_label": "New shop", "name": "A"}],
        "refused": [],
    }
    session.save()
    html = club_admin.get(reverse("agent_access:changes", args=[club.slug])).content.decode()
    assert "1 proposal approved" in html


def test_session_action_roundtrip():
    assert BulkResult([], [], action="reject").to_session()["action"] == "reject"
    assert (
        BulkResult.from_session(
            {"approved": [{"pk": 1, "kind_label": "k", "name": "n"}], "action": "weird"}
        ).action
        == "approve"
    )
