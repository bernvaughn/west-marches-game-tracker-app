import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from agent_access.models import ProposedBatch
from config import plans
from sandbox.models import DemoSandbox

pytestmark = [pytest.mark.django_db, pytest.mark.story("U383")]

WHOAMI = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "tools/call",
    "params": {"name": "whoami", "arguments": {}},
}


def _owner(club, plan):
    owner = User.objects.create_user(
        f"{plan}-o@example.com", password="pw", display_name="O", plan=plan
    )
    club.owner = owner
    club.save()


def test_free_club_token_refused(mcp_raw, gm_connection, club):
    _owner(club, plans.FREE)
    assert mcp_raw(gm_connection[1], WHOAMI).status_code == 401


def test_plus_club_token_accepted(mcp_raw, gm_connection, club):
    _owner(club, plans.PLUS)
    assert mcp_raw(gm_connection[1], WHOAMI).status_code == 200


def test_archived_club_token_refused(mcp_raw, gm_connection, club):
    _owner(club, plans.PLUS)
    club.archived_at = timezone.now()
    club.save()
    assert mcp_raw(gm_connection[1], WHOAMI).status_code == 401


def test_sandbox_club_token_accepted(mcp_raw, gm_connection, club, game_master):
    _owner(club, plans.FREE)
    DemoSandbox.objects.create(slot=1, club=club, visitor=game_master)
    assert mcp_raw(gm_connection[1], WHOAMI).status_code == 200


def test_free_club_pages_show_notice_and_keep_data(login, club, game_master, gm_connection):
    _owner(club, plans.FREE)
    batch = ProposedBatch.objects.create(
        club=club,
        connection=gm_connection[0],
        user=game_master,
        date=timezone.localdate(),
        idempotency_key="k1",
    )
    client = login(game_master)
    for name in ("index", "connections"):
        url = reverse(f"agent_access:{name}", args=[club.slug])
        response = client.get(url)
        assert response.status_code == 403
        assert "needs the Plus plan" in response.content.decode()
    assert ProposedBatch.objects.filter(pk=batch.pk).exists()


def test_plus_club_index_opens(login, club, game_master):
    _owner(club, plans.PLUS)
    url = reverse("agent_access:index", args=[club.slug])
    assert login(game_master).get(url).status_code == 200
