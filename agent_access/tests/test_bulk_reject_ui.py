"""Tests for the bulk reject UI: button, confirm modal with reason, result (A122)."""

import pytest
from django.test import Client
from django.urls import reverse

from agent_access.models import ProposedChange
from agent_access.services.bulk import BULK_APPROVE_LIMIT

pytestmark = pytest.mark.story("A122")


@pytest.fixture
def make_pending(club, gm_connection):
    def _make(name="Cart", **kw):
        return ProposedChange.objects.create(
            club=club,
            connection=gm_connection[0],
            kind="shop_create",
            payload={"name": name},
            status=kw.pop("status", "pending"),
            **kw,
        )

    return _make


def _confirm_url(club):
    return reverse("agent_access:change_bulk_confirm", args=[club.slug])


def _list_url(club, status=None):
    url = reverse("agent_access:changes", args=[club.slug])
    return f"{url}?status={status}" if status else url


@pytest.mark.django_db
def test_list_has_disabled_outline_reject_button(club_admin_client, club, make_pending):
    make_pending()
    html = club_admin_client.get(_list_url(club)).content.decode()
    assert "Reject selected" in html
    assert 'data-wm-bulk-action="reject"' in html
    assert "btn btn-sm btn-outline-danger" in html
    assert "flex-wrap" in html


@pytest.mark.django_db
def test_other_tabs_have_no_reject_button(club_admin_client, club, make_pending):
    make_pending(status="approved")
    html = club_admin_client.get(_list_url(club, "approved")).content.decode()
    assert "Reject selected" not in html


@pytest.mark.django_db
def test_confirm_reject_shows_reason_and_posts_to_reject(club_admin_client, club, make_pending):
    a, b = make_pending("A"), make_pending("B")
    resp = club_admin_client.post(
        _confirm_url(club), {"change_ids": [a.pk, b.pk], "action": "reject"}
    )
    html = resp.content.decode()
    assert "Reject 2 proposed changes?" in html
    assert reverse("agent_access:change_bulk_reject", args=[club.slug]) in html
    assert 'name="reason"' in html
    assert "Reason (optional)" in html
    assert f'name="change_ids" value="{a.pk}"' in html


@pytest.mark.django_db
def test_confirm_without_action_is_approve(club_admin_client, club, make_pending):
    a = make_pending("A")
    html = club_admin_client.post(_confirm_url(club), {"change_ids": [a.pk]}).content.decode()
    assert "Approve 1 proposed change?" in html
    assert 'name="reason"' not in html
    assert reverse("agent_access:change_bulk_approve", args=[club.slug]) in html


@pytest.mark.django_db
def test_confirm_reject_empty_and_limit(club_admin_client, club):
    html = club_admin_client.post(
        _confirm_url(club), {"change_ids": [999999], "action": "reject"}
    ).content.decode()
    assert "Nothing to reject" in html
    ids = list(range(1, BULK_APPROVE_LIMIT + 2))
    html = club_admin_client.post(
        _confirm_url(club), {"change_ids": ids, "action": "reject"}
    ).content.decode()
    assert "Too many changes selected" in html


@pytest.mark.django_db
def test_confirm_reject_forbidden_for_gm_and_player(game_master, player, club, login):
    for user in (game_master, player):
        resp = login(user).post(_confirm_url(club), {"change_ids": [1], "action": "reject"})
        assert resp.status_code == 403


@pytest.mark.django_db
def test_end_to_end_reject_with_reason(club_admin_client, club, make_pending):
    a, b = make_pending("A"), make_pending("B")
    ids = [a.pk, b.pk]
    club_admin_client.post(_confirm_url(club), {"change_ids": ids, "action": "reject"})
    resp = club_admin_client.post(
        reverse("agent_access:change_bulk_reject", args=[club.slug]),
        {"change_ids": ids, "reason": "Not needed"},
    )
    assert resp.status_code == 302
    for c in (a, b):
        c.refresh_from_db()
        assert c.status == "rejected"
        assert c.decision_note == "Not needed"
    page = club_admin_client.get(_list_url(club)).content.decode()
    assert "2 proposals rejected" in page


@pytest.mark.browser
def test_bulk_reject_browser_phone(club_admin, club, make_pending, live_server):
    from playwright.sync_api import expect, sync_playwright

    for i in range(2):
        make_pending(f"Shop {i}")
    client = Client()
    client.force_login(club_admin)
    session_id = client.cookies["sessionid"].value

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        csp = []
        page.on("console", lambda m: csp.append(m.text) if "csp" in m.text.lower() else None)
        page.goto(f"{live_server.url}/c/{club.slug}/agent/proposed-changes/")
        page.wait_for_load_state("networkidle")

        approve = page.locator('[data-wm-bulk-action="approve"]')
        reject = page.locator('[data-wm-bulk-action="reject"]')
        expect(approve).to_be_disabled()
        expect(reject).to_be_disabled()

        buttons = [
            page.locator("[data-wm-check-all]"),
            page.locator("[data-wm-check-none]"),
            approve,
            reject,
        ]
        for btn in buttons:
            expect(btn).to_be_visible()
            box = btn.bounding_box()
            assert box["x"] >= 0 and box["x"] + box["width"] <= 390
        assert page.evaluate(
            "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
        )

        page.locator('input[name="change_ids"]').first.check()
        expect(approve).to_be_enabled()
        expect(reject).to_be_enabled()

        reject.click()
        modal = page.locator("#app-modal .modal-content")
        expect(modal.locator('textarea[name="reason"]')).to_be_visible()
        modal.locator('textarea[name="reason"]').fill("Duplicate")
        modal.locator('button[type="submit"]').click()
        page.wait_for_load_state("networkidle")
        expect(page.locator("body")).to_contain_text("rejected")
        assert not csp, f"CSP violations: {csp}"
        context.close()
        browser.close()

    assert ProposedChange.objects.filter(status="rejected", decision_note="Duplicate").count() == 1
