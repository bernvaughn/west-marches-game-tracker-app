import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from accounts.models import Membership, User
from agent_access.models import AgentConnection, ProposedBatch, ProposedLine
from agent_access.tokens import create_token
from play_sessions.models import PlaySession, SessionTable

pytestmark = [pytest.mark.story("A124"), pytest.mark.django_db]


def make(club, conn, user, key, status="pending", **kw):
    return ProposedBatch.objects.create(
        club=club,
        connection=conn,
        user=user,
        date=timezone.localdate(),
        idempotency_key=key,
        status=status,
        **kw,
    )


@pytest.fixture
def conn(gm_connection):
    return gm_connection[0]


def rows(result):
    return result["structuredContent"]["batches"]


def test_default_pending_and_all_newest_first(call, gm_connection, conn, club, game_master):
    _, secret = gm_connection
    a = make(club, conn, game_master, "a")
    b = make(club, conn, game_master, "b", status="confirmed")
    c = make(club, conn, game_master, "c")
    err, res = call(secret, "list_batches")
    assert not err
    assert [r["batch_id"] for r in rows(res)] == [c.pk, a.pk]
    err, res = call(secret, "list_batches", status="all")
    assert [r["batch_id"] for r in rows(res)] == [c.pk, b.pk, a.pk]
    assert res["structuredContent"]["total"] == 3
    err, res = call(secret, "list_batches", status="confirmed")
    assert [r["batch_id"] for r in rows(res)] == [b.pk]


def test_bad_status_is_refused(call, gm_connection):
    err, res = call(gm_connection[1], "list_batches", status="bogus")
    assert err
    assert "status must be one of: all, confirmed, discarded, pending, reversed." in str(res)


def test_other_connection_and_club_are_hidden(
    call, gm_connection, conn, club, other_club, game_master, character
):
    _, secret = gm_connection
    mine = make(club, conn, game_master, "mine")
    _, _s = create_token(game_master, club, "Second")
    second = AgentConnection.objects.exclude(pk=conn.pk).get(club=club)
    make(club, second, game_master, "theirs")
    other_user = User.objects.create_user("o@example.com", password="pw")
    Membership.objects.create(user=other_user, club=other_club, is_game_master=True)
    oconn, _ = create_token(other_user, other_club, "Other")
    make(other_club, oconn, other_user, "far")
    _, res = call(secret, "list_batches", status="all")
    assert [r["batch_id"] for r in rows(res)] == [mine.pk]


def test_row_shape_has_no_lines_or_notes(call, gm_connection, conn, club, game_master, character):
    batch = make(club, conn, game_master, "k", source_notes="secret notes")
    ProposedLine.objects.create(batch=batch, character=character, coins=5, note="line note")
    _, res = call(gm_connection[1], "list_batches")
    (row,) = rows(res)
    assert set(row) == {
        "batch_id",
        "status",
        "date",
        "idempotency_key",
        "line_count",
        "created",
        "confirmed_at",
        "reversed_at",
        "review_url",
    }
    assert row["line_count"] == 1
    assert row["idempotency_key"] == "k"
    assert row["confirmed_at"] is None
    assert row["review_url"].endswith(f"/{batch.pk}/") or str(batch.pk) in row["review_url"]
    assert "secret notes" not in str(res) and "line note" not in str(res)


def test_paging(call, gm_connection, conn, club, game_master):
    for i in range(3):
        make(club, conn, game_master, f"k{i}")
    _, res = call(gm_connection[1], "list_batches", limit=1)
    data = res["structuredContent"]
    assert data["has_more"] is True and data["total"] == 3 and len(data["batches"]) == 1


def test_guest_gm_is_refused(call, club):
    guest = User.objects.create_user("guest@example.com", password="pw", display_name="G")
    Membership.objects.create(user=guest, club=club)
    session = PlaySession.objects.create(club=club, title="S", starts_at=timezone.now())
    SessionTable.objects.create(session=session, gm=guest, gm_is_guest=True)
    secret = create_token(guest, club, "Guest")[1]
    err, res = call(secret, "list_batches")
    assert err and "guest GM's connection can only use" in str(res)


def test_query_count_does_not_grow(call, gm_connection, conn, club, game_master):
    secret = gm_connection[1]
    make(club, conn, game_master, "one")
    with CaptureQueriesContext(connection) as one:
        call(secret, "list_batches")
    make(club, conn, game_master, "two")
    make(club, conn, game_master, "three")
    with CaptureQueriesContext(connection) as three:
        call(secret, "list_batches")
    assert len(three) == len(one)
