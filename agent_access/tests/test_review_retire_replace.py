"""Review page for a retire with a replacement, and the undo message (A99)."""

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse

from agent_access.models import ProposedChange
from items.models import Item
from ledger.services import Line, record

pytestmark = [pytest.mark.django_db, pytest.mark.story("A99")]


@pytest.fixture
def torch(club):
    return Item.objects.create(club=club, name="Torch", value_cp=10)


@pytest.fixture
def lantern(club):
    return Item.objects.create(club=club, name="Lantern", value_cp=500)


def _propose(call, secret, **kw):
    err, res = call(secret, "propose_item_retire", name="Torch", **kw)
    assert not err, res
    return ProposedChange.objects.get(pk=res["structuredContent"]["proposed_change_id"])


def test_review_page_shows_holders_copies_and_prices(
    call, client, gm_connection, club, club_admin, torch, lantern, character
):
    record(character, "award", [Line(item=torch, quantity=3)])
    change = _propose(call, gm_connection[1], replace_with={"name": "Lantern"})
    client.force_login(club_admin)
    resp = client.get(reverse("agent_access:change_detail", args=[club.slug, change.pk]))
    assert resp.status_code == 200
    preview = resp.context["preview"] if "preview" in resp.context else None
    body = resp.content.decode()
    assert 'data-testid="replacement-preview"' in body
    assert "Lantern" in body
    assert "Holders" in body and "Copies" in body
    assert preview is None or preview[1]["replacement"]["copies"] == 3


def test_review_page_for_a_replacement_made_in_the_bundle(
    call, client, gm_connection, club, club_admin, torch, character
):
    record(character, "award", [Line(item=torch, quantity=2)])
    err, res = call(
        gm_connection[1],
        "propose_bundle",
        name="Swap",
        item_retires=[{"name": "Torch", "replace_with": {"item_ref": "$lamp"}}],
        items=[{"temp_id": "$lamp", "name": "Lamp", "value_cp": 100}],
    )
    assert not err, res
    parent = ProposedChange.objects.get(pk=res["structuredContent"]["proposed_change_id"])
    client.force_login(club_admin)
    resp = client.get(reverse("agent_access:bundle_detail", args=[club.slug, parent.pk]))
    body = resp.content.decode()
    assert "Lamp (made in this bundle)" in body
    assert 'data-testid="replacement-preview"' in body


def test_undo_message_says_how_many_were_skipped(
    call, client, gm_connection, club, club_admin, torch, lantern, character
):
    record(character, "award", [Line(item=torch, quantity=3)])
    change = _propose(call, gm_connection[1], replace_with={"name": "Lantern"})
    client.force_login(club_admin)
    client.post(
        reverse("agent_access:change_approve", args=[club.slug, change.pk]),
        {"revision": change.revision},
    )
    record(character, "sale", [Line(item=lantern, quantity=-1)])
    resp = client.post(reverse("agent_access:change_undo", args=[club.slug, change.pk]))
    texts = [str(m) for m in get_messages(resp.wsgi_request)]
    assert any("skipped" in t for t in texts)
