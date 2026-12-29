"""GM decisions through the proposal pages and the review inbox."""

import pytest
from django.urls import reverse

from accounts.review_inbox import NOT_FOUND, InboxDecisionError
from agent_access.approvals import pending_changes
from agent_access.hooks_inbox import CHANGES
from agent_access.services.changes import propose
from agent_access.tokens import create_token
from ledger.models import LootParcel

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2375")]


@pytest.fixture(params=["parcel_create", "parcel_update"])
def proposal(request, gm_connection, club):
    payload = {"name": "Vault", "coins": 1}
    if request.param == "parcel_update":
        payload["parcel_id"] = LootParcel.objects.create(club=club, name="Cache", coins=3).pk
    return propose(gm_connection[0], request.param, payload)[0]


def url(change, action):
    return reverse(f"agent_access:change_{action}", args=[change.club.slug, change.pk])


def test_gm_reviews_from_list(gm_client, proposal):
    listing = reverse("agent_access:changes", args=[proposal.club.slug])
    response = gm_client.get(listing)
    assert response.status_code == 200
    assert url(proposal, "detail") in response.content.decode()
    assert b"wm-bulk-form" not in response.content
    assert b"change_ids" not in response.content
    detail = gm_client.get(url(proposal, "detail"))
    assert not detail.context["read_only"]
    assert detail.context["editable"]
    assert (
        gm_client.post(
            url(proposal, "edit"), {"field_coins": 7, "field_location_id": ""}
        ).status_code
        == 302
    )
    proposal.refresh_from_db()
    assert proposal.edited_payload["coins"] == 7
    gm_client.post(url(proposal, "approve"), {"revision": proposal.revision})
    proposal.refresh_from_db()
    assert proposal.status == "approved"
    assert LootParcel.objects.get(club=proposal.club, name="Vault").coins == 7
    assert (
        url(proposal, "detail") in gm_client.get(listing, {"status": "approved"}).content.decode()
    )
    gm_client.post(url(proposal, "undo"))
    proposal.refresh_from_db()
    assert proposal.status == "reversed"
    assert not LootParcel.objects.filter(club=proposal.club, name="Vault").exists()


def test_gm_rejects_from_detail(gm_client, proposal):
    gm_client.post(url(proposal, "reject"), {"reason": "Duplicate"})
    proposal.refresh_from_db()
    assert proposal.status == "rejected"


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_gm_inbox(gm_client, proposal, action, make_change):
    club = proposal.club
    hidden = make_change(connection=proposal.connection)
    inbox = gm_client.get(reverse("accounts:review_inbox", args=[club.slug]))
    rows = [item for item, _ in inbox.context["rows"] if item.source == "proposed_changes"]
    assert [item.item_key for item in rows] == [str(proposal.pk)]
    assert rows[0].open_url == url(proposal, "detail")
    assert gm_client.get(rows[0].open_url).context["editable"]
    preview = reverse(
        "accounts:review_inbox_preview", args=[club.slug, "proposed_changes", proposal.pk]
    )
    assert gm_client.get(preview).status_code == 200
    hidden_url = reverse(
        "accounts:review_inbox_preview", args=[club.slug, "proposed_changes", hidden.pk]
    )
    assert gm_client.get(hidden_url).status_code == 404
    decide = reverse("accounts:review_inbox_decide", args=[club.slug])
    data = {"source": "proposed_changes", "action": action, "revision": proposal.revision}
    with pytest.raises(InboxDecisionError, match=NOT_FOUND):
        CHANGES.decide(inbox.wsgi_request, str(hidden.pk), action, "")
    gm_client.post(decide, {**data, "item_key": hidden.pk})
    hidden.refresh_from_db()
    assert hidden.status == "pending"
    gm_client.post(decide, {**data, "item_key": proposal.pk})
    proposal.refresh_from_db()
    assert proposal.status == {"approve": "approved", "reject": "rejected"}[action]


def test_gm_count_and_filters(gm_client, proposal, make_change, club_admin_client):
    club = proposal.club
    conn = proposal.connection
    make_change(connection=conn)
    bundle = make_change(connection=conn, kind="bundle")
    child = make_change(connection=conn, kind=proposal.kind, parent=bundle)
    make_change(connection=conn, kind=proposal.kind, status="rejected")
    listing = reverse("agent_access:changes", args=[club.slug])
    response = gm_client.get(listing)
    assert response.context["changes"] == [proposal]
    assert pending_changes(response.wsgi_request)[1] == 1
    assert gm_client.get(listing, {"kind": "shop_create"}).context["changes"] == []
    assert gm_client.post(url(child, "approve"), {"revision": child.revision}).status_code == 403
    admin = club_admin_client.get(listing)
    assert pending_changes(admin.wsgi_request)[1] == 3
    assert b"wm-bulk-form" in admin.content


def test_admin_only_actions(gm_client, proposal):
    for action in ("bulk_confirm", "bulk_approve", "bulk_reject"):
        endpoint = reverse(f"agent_access:change_{action}", args=[proposal.club.slug])
        assert gm_client.post(endpoint, {"change_ids": [proposal.pk]}).status_code == 403
    assert gm_client.post(url(proposal, "send_to_site_admins")).status_code == 403


def test_other_kinds_keep_admin_refusal(gm_client, make_change, club_admin, club):
    conn, _ = create_token(club_admin, club, "Admin agent")
    for kind in ("shop_create", "bundle", "feature_request", "unknown"):
        change = make_change(connection=conn, kind=kind)
        detail = url(change, "detail")
        missing = reverse("agent_access:change_detail", args=[club.slug, change.pk + 1000])
        refused = gm_client.get(detail)
        assert refused.status_code == 403
        assert refused.context["exception"] == gm_client.get(missing).context["exception"]
        for action in ("edit", "approve", "reject", "undo", "send_to_site_admins"):
            assert gm_client.post(url(change, action)).status_code == 403
        change.refresh_from_db()
        assert change.status == "pending"


def test_player_cannot_decide(login, player, proposal):
    client = login(player)
    assert client.get(reverse("agent_access:changes", args=[proposal.club.slug])).status_code == 403
    assert client.get(url(proposal, "detail")).status_code == 403
    for action in ("edit", "approve", "reject", "undo"):
        assert client.post(url(proposal, action)).status_code == 403
    assert (
        client.get(reverse("accounts:review_inbox", args=[proposal.club.slug])).status_code == 404
    )


@pytest.mark.browser
def test_gm_approves_on_phone(live_server, gm_client, gm_connection, club):
    from playwright.sync_api import expect, sync_playwright

    change, _ = propose(gm_connection[0], "parcel_create", {"name": "Cave haul", "coins": 5})
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 800})
        page.context.add_cookies(
            [
                {
                    "name": "sessionid",
                    "value": gm_client.cookies["sessionid"].value,
                    "url": live_server.url,
                }
            ]
        )
        page.goto(live_server.url + reverse("agent_access:changes", args=[club.slug]))
        page.locator(f'a[href="{url(change, "detail")}"]').first.click()
        approve = page.get_by_role("button", name="Save edits & approve", exact=True).first
        expect(approve).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        approve.click()
        expect(page.locator(f'form[action="{url(change, "undo")}"]')).to_be_visible()
        browser.close()
    change.refresh_from_db()
    assert change.status == "approved"
