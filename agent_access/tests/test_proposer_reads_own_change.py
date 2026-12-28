"""The proposer reads their own proposed change and hears the decision (U1135)."""

import pytest
from django.urls import reverse

from agent_access.models import ProposedChange
from agent_access.services.changes import approve, reject
from agent_access.tests.conftest import H
from conftest import _member
from player_items.models import PlayerNotice
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.story("U1135"), pytest.mark.django_db]

NEXT_STEP = "A club admin must approve this."


def call(mcp_raw, secret, name, **arguments):
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    }
    return mcp_raw(secret, body, headers=H).json()["result"]["structuredContent"]


@pytest.fixture
def change(mcp_raw, gm_connection):
    _, secret = gm_connection
    result = call(mcp_raw, secret, "propose_feature_request", text="Add a print button.")
    return ProposedChange.objects.get(pk=result["proposed_change_id"])


def detail_url(club, change):
    return reverse("agent_access:change_detail", args=[club.slug, change.pk])


def test_proposer_reads_pending_read_only(change, club, game_master, login):
    response = login(game_master).get(detail_url(club, change))
    assert response.status_code == 200
    html = strip_tokens(response.content.decode())
    assert "Waiting for a club admin" in html
    for name in ("change_approve", "change_reject", "change_edit", "change_undo"):
        assert reverse(f"agent_access:{name}", args=[club.slug, change.pk]) not in html
    assert "Undo" not in html


def test_proposer_reads_rejected_with_note(change, club, game_master, club_admin, login):
    reject(change, club_admin, "Not now")
    html = login(game_master).get(detail_url(club, change)).content.decode()
    assert "Rejected" in html
    assert "Not now" in html
    assert "Waiting for a club admin" not in html


def test_proposer_sees_no_undo_when_approved(change, club, game_master, club_admin, login):
    approve(change, club_admin)
    response = login(game_master).get(detail_url(club, change))
    assert response.status_code == 200
    assert reverse("agent_access:change_undo", args=[club.slug, change.pk]) not in (
        response.content.decode()
    )


def test_others_are_refused(change, club, player, login):
    other_gm = _member(club, "gm2@example.com", "GM Two", is_game_master=True)
    for user in (other_gm, player):
        assert login(user).get(detail_url(club, change)).status_code == 403
    outsider = _member(club.__class__.objects.create(name="B", slug="b"), "o@example.com", "O")
    assert login(outsider).get(detail_url(club, change)).status_code in (403, 404)


def test_unknown_id_is_403_for_non_admin(club, game_master, login):
    url = reverse("agent_access:change_detail", args=[club.slug, 999999])
    assert login(game_master).get(url).status_code == 403


def test_admin_still_sees_controls(change, club, club_admin, login):
    html = login(club_admin).get(detail_url(club, change)).content.decode()
    assert reverse("agent_access:change_approve", args=[club.slug, change.pk]) in html
    assert "Waiting for a club admin" not in html


def test_approve_and_reject_notify_proposer(mcp_raw, gm_connection, club, game_master, club_admin):
    _, secret = gm_connection
    ids = [
        call(mcp_raw, secret, "propose_feature_request", text=f"Idea {n}")["proposed_change_id"]
        for n in range(2)
    ]
    approve(ProposedChange.objects.get(pk=ids[0]), club_admin)
    reject(ProposedChange.objects.get(pk=ids[1]), club_admin, "Too big")
    notices = list(PlayerNotice.objects.filter(membership__user=game_master).order_by("pk"))
    assert len(notices) == 2
    assert all(n.kind == PlayerNotice.Kind.GENERIC for n in notices)
    assert "approved" in notices[0].text
    assert "rejected" in notices[1].text
    assert "Too big" in notices[1].text


def test_no_notice_when_actor_is_proposer(change, game_master):
    reject(change, game_master, "Changed my mind")
    assert not PlayerNotice.objects.exists()


def test_mcp_result_names_next_step(mcp_raw, gm_connection, club_admin):
    _, secret = gm_connection
    result = call(mcp_raw, secret, "propose_feature_request", text="Add a print button.")
    assert result["next_step"] == NEXT_STEP
    approve(ProposedChange.objects.get(pk=result["proposed_change_id"]), club_admin)
    listed = call(mcp_raw, secret, "list_proposed_changes", status="approved")
    rows = next(v for v in listed.values() if isinstance(v, list))
    assert rows[0]["next_step"] is None
