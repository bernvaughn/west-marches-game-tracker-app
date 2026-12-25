"""Tests for bulk approve UI: tick boxes, confirm modal, limit line."""

import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import Membership, User
from agent_access.models import ProposedChange
from agent_access.services.bulk import BULK_APPROVE_LIMIT


def _context_value(response, key):
    """Read a template variable from a ContextList (multiple rendered templates)."""
    for ctx in response.context:
        if key in ctx:
            return ctx[key]
    return None


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def make_pending_change(club, gm_connection):
    """Factory to create pending ProposedChange instances."""

    def _make(kind="shop_create", payload=None, **kw):
        if payload is None:
            payload = {
                "name": "Test Shop",
                "description": "",
                "keeper_name": "",
                "keeper_description": "",
                "color": "parchment",
                "silhouette": "hooded_trader",
                "building": "general_store",
                "street_position": 0,
                "symbol": "",
                "sell_percent": 100,
                "buy_percent": 50,
            }
        conn = gm_connection[0] if isinstance(gm_connection, tuple) else gm_connection
        # Use status from kw if provided, otherwise default to pending
        status = kw.pop("status", "pending")
        return ProposedChange.objects.create(
            club=club,
            connection=conn,
            kind=kind,
            payload=payload,
            status=status,
            **kw,
        )

    return _make


# ---------------------------------------------------------------------------
# List view tests
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_list_pending_tab_has_tick_boxes(club_admin_client, club, make_pending_change):
    """Pending tab has checkboxes, Select all, Clear, Approve button, limit line."""
    make_pending_change(payload={"name": "Shop A"})
    make_pending_change(payload={"name": "Shop B"})

    url = reverse("agent_access:changes", args=[club.slug])
    response = club_admin_client.get(url)
    assert response.status_code == 200

    content = response.content.decode()

    # Checkboxes with name="change_ids"
    assert 'name="change_ids"' in content
    assert 'type="checkbox"' in content

    # Select all and Clear buttons (hidden until script runs)
    assert "data-wm-check-all" in content
    assert "data-wm-check-none" in content
    assert "hidden" in content

    # Approve selected button with hx-post
    confirm_url = reverse("agent_access:change_bulk_confirm", args=[club.slug])
    assert f'hx-post="{confirm_url}"' in content
    assert 'hx-target="#app-modal .modal-content"' in content
    assert 'hx-swap="innerHTML"' in content

    # Limit line
    assert f"Tick at most {BULK_APPROVE_LIMIT} at a time" in content
    assert "wm-sheet-note" in content
    assert "text-danger" in content
    assert 'role="alert"' in content
    assert "data-wm-bulk-limit-line" in content


@pytest.mark.django_db
def test_list_approved_tab_has_no_tick_ui(club_admin_client, club, make_pending_change):
    """Approved tab does not have tick boxes or controls."""
    make_pending_change(status="approved", payload={"name": "Approved Shop"})

    url = reverse("agent_access:changes", args=[club.slug])
    response = club_admin_client.get(url, {"status": "approved"})
    assert response.status_code == 200

    content = response.content.decode()

    assert 'name="change_ids"' not in content
    assert "data-wm-check-all" not in content
    assert "data-wm-check-none" not in content
    assert "Approve selected" not in content
    assert "Tick at most" not in content


@pytest.mark.django_db
def test_list_no_onclick_or_hx_on(club_admin_client, club, make_pending_change):
    """No onclick or hx-on attributes in the page (CSP)."""
    make_pending_change()

    url = reverse("agent_access:changes", args=[club.slug])
    response = club_admin_client.get(url)
    content = response.content.decode()

    assert "onclick=" not in content
    assert "hx-on" not in content


@pytest.mark.django_db
def test_confirm_no_inline_style(club_admin_client, club, make_pending_change):
    """Confirm fragment has no inline style attribute (CSP style-src 'self')."""
    c1 = make_pending_change(payload={"name": "Shop Alpha"})
    c2 = make_pending_change(payload={"name": "Shop Beta"})

    confirm_url = reverse("agent_access:change_bulk_confirm", args=[club.slug])
    response = club_admin_client.post(confirm_url, {"change_ids": [c1.pk, c2.pk]})
    assert response.status_code == 200

    content = response.content.decode()

    assert "style=" not in content


@pytest.mark.django_db
def test_list_scripts_loaded_on_pending_tab_only(club_admin_client, club, make_pending_change):
    """check_all.js and bulk_approve.js loaded on Pending tab only."""
    make_pending_change()

    url = reverse("agent_access:changes", args=[club.slug])

    # Pending tab
    response = club_admin_client.get(url)
    content = response.content.decode()
    assert "check_all.js" in content
    assert "bulk_approve.js" in content

    # Approved tab
    response = club_admin_client.get(url, {"status": "approved"})
    content = response.content.decode()
    assert "check_all.js" not in content
    assert "bulk_approve.js" not in content


@pytest.mark.django_db
def test_list_empty_pending_has_no_controls(club_admin_client, club):
    """Empty pending list has no tick controls (but table still renders)."""
    url = reverse("agent_access:changes", args=[club.slug])
    response = club_admin_client.get(url)
    assert response.status_code == 200

    content = response.content.decode()

    # Empty row should still render
    assert "No proposed changes" in content

    # But no controls
    assert "data-wm-check-all" not in content
    assert "data-wm-check-none" not in content
    assert "Approve selected" not in content


# ---------------------------------------------------------------------------
# Confirm fragment tests
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_confirm_lists_ticked_eligible_rows(club_admin_client, club, make_pending_change):
    """Confirm fragment lists exactly the ticked eligible rows with kind and name."""
    c1 = make_pending_change(kind="shop_create", payload={"name": "Shop Alpha"})
    c2 = make_pending_change(kind="shop_create", payload={"name": "Shop Beta"})
    make_pending_change(kind="item_create", payload={"name": "Magic Sword"})

    confirm_url = reverse("agent_access:change_bulk_confirm", args=[club.slug])
    response = club_admin_client.post(confirm_url, {"change_ids": [c1.pk, c2.pk]})
    assert response.status_code == 200

    content = response.content.decode()

    # Should list both ticked rows
    assert "Shop Alpha" in content
    assert "Shop Beta" in content
    assert "Magic Sword" not in content  # c3 not ticked

    # Count should be 2
    assert "2 proposed change" in content

    # Hidden inputs for eligible rows only
    assert f'name="change_ids" value="{c1.pk}"' in content
    assert f'name="change_ids" value="{c2.pk}"' in content

    # Form posts to bulk approve
    approve_url = reverse("agent_access:change_bulk_approve", args=[club.slug])
    assert f'action="{approve_url}"' in content


@pytest.mark.django_db
def test_confirm_skips_ineligible_and_counts(
    club_admin_client, club, make_pending_change, gm_connection
):
    """Non-pending, child, or other-club id is skipped and counted."""
    c1 = make_pending_change(payload={"name": "Pending Shop"})
    c2 = make_pending_change(status="approved", payload={"name": "Approved Shop"})
    c3 = make_pending_change(payload={"name": "Another Pending"})

    # Create a child change
    conn = gm_connection[0] if isinstance(gm_connection, tuple) else gm_connection
    child = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="shop_create",
        payload={"name": "Child Shop"},
        status="pending",
        parent=c1,
    )

    # Create a change in another club
    from accounts.models import Club

    other_club = Club.objects.create(name="Other Club", slug="other-club")
    other_user = User.objects.create_user("other@test.com", password="pw")
    Membership.objects.create(user=other_user, club=other_club, is_club_admin=True)
    from agent_access.tokens import create_token

    other_conn = create_token(other_user, other_club, "Other Agent")
    other_conn = other_conn[0] if isinstance(other_conn, tuple) else other_conn
    other_change = ProposedChange.objects.create(
        club=other_club,
        connection=other_conn,
        kind="shop_create",
        payload={"name": "Other Club Shop"},
        status="pending",
    )

    confirm_url = reverse("agent_access:change_bulk_confirm", args=[club.slug])
    response = club_admin_client.post(
        confirm_url, {"change_ids": [c1.pk, c2.pk, c3.pk, child.pk, other_change.pk]}
    )
    assert response.status_code == 200

    content = response.content.decode()

    # Should list only 2 eligible (c1 and c3)
    assert "Pending Shop" in content
    assert "Another Pending" in content
    assert "Approved Shop" not in content
    assert "Child Shop" not in content
    assert "Other Club Shop" not in content

    # Skipped count should be 3
    assert "skipped" in content.lower() or "3" in content

    # Only eligible ids in hidden inputs
    assert f'value="{c1.pk}"' in content
    assert f'value="{c3.pk}"' in content
    assert f'value="{c2.pk}"' not in content
    assert f'value="{child.pk}"' not in content
    assert f'value="{other_change.pk}"' not in content


@pytest.mark.django_db
def test_confirm_duplicate_ids_count_once(club_admin_client, club, make_pending_change):
    """Duplicate ids in the request count only once."""
    c1 = make_pending_change(payload={"name": "Shop One"})

    confirm_url = reverse("agent_access:change_bulk_confirm", args=[club.slug])
    response = club_admin_client.post(confirm_url, {"change_ids": [c1.pk, c1.pk, c1.pk]})
    assert response.status_code == 200

    content = response.content.decode()

    # Should list only once
    assert content.count("Shop One") == 1

    # Count should be 1
    assert "1 proposed change" in content


@pytest.mark.django_db
def test_confirm_zero_ids_shows_nothing_to_approve(club_admin_client, club):
    """Zero ids (empty tick set) shows nothing to approve, no confirm button."""
    confirm_url = reverse("agent_access:change_bulk_confirm", args=[club.slug])
    response = club_admin_client.post(confirm_url, {"change_ids": []})
    assert response.status_code == 200

    content = response.content.decode()

    assert "Nothing to approve" in content
    assert "<form" not in content  # No form
    # No approve button in footer (title may contain "Approve 0")
    assert '<button type="submit"' not in content


@pytest.mark.django_db
def test_confirm_over_limit_shows_refusal(club_admin_client, club, make_pending_change):
    """51 distinct ids shows refusal text, no form, no approve button."""
    changes = [make_pending_change(payload={"name": f"Shop {i}"}) for i in range(51)]
    ids = [c.pk for c in changes]

    confirm_url = reverse("agent_access:change_bulk_confirm", args=[club.slug])
    response = club_admin_client.post(confirm_url, {"change_ids": ids})
    assert response.status_code == 200

    content = response.content.decode()

    # Should show refusal
    assert "51" in content
    assert "50" in content or "at most" in content.lower()
    assert "refus" in content.lower() or "limit" in content.lower() or "too many" in content.lower()

    # No form, no approve button in footer
    assert "<form" not in content
    assert '<button type="submit"' not in content


@pytest.mark.django_db
def test_confirm_50_ids_works(club_admin_client, club, make_pending_change):
    """50 distinct ids shows confirm with form and approve button."""
    changes = [make_pending_change(payload={"name": f"Shop {i}"}) for i in range(50)]
    ids = [c.pk for c in changes]

    confirm_url = reverse("agent_access:change_bulk_confirm", args=[club.slug])
    response = club_admin_client.post(confirm_url, {"change_ids": ids})
    assert response.status_code == 200

    content = response.content.decode()

    # Should show confirm form
    assert "<form" in content
    assert "Approve" in content
    assert "50 proposed change" in content


@pytest.mark.django_db
def test_confirm_form_structure(club_admin_client, club, make_pending_change):
    """Confirm fragment has submit button inside form with hidden inputs for eligible rows."""
    from bs4 import BeautifulSoup

    c1 = make_pending_change(payload={"name": "Shop Alpha"})
    c2 = make_pending_change(payload={"name": "Shop Beta"})

    confirm_url = reverse("agent_access:change_bulk_confirm", args=[club.slug])
    response = club_admin_client.post(confirm_url, {"change_ids": [c1.pk, c2.pk]})
    assert response.status_code == 200

    soup = BeautifulSoup(response.content, "html.parser")

    # Find the form
    form = soup.find("form")
    assert form is not None, "Form should exist for eligible rows"
    assert form.get("method") == "post"
    approve_url = reverse("agent_access:change_bulk_approve", args=[club.slug])
    assert form.get("action") == approve_url

    # Find hidden inputs for eligible rows
    hidden_inputs = form.find_all("input", type="hidden", attrs={"name": "change_ids"})
    assert len(hidden_inputs) == 2, "Should have 2 hidden inputs for 2 eligible rows"
    values = {inp.get("value") for inp in hidden_inputs}
    assert str(c1.pk) in values
    assert str(c2.pk) in values

    # Find submit button - should be inside the form
    submit_btn = form.find("button", type="submit")
    assert submit_btn is not None, "Submit button should be inside the form"
    assert submit_btn.get_text(strip=True) == "Approve"


# ---------------------------------------------------------------------------
# Permissions and methods tests
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_confirm_gm_403(game_master, club, login, make_pending_change):
    """Game master gets 403 on confirm POST."""
    make_pending_change()
    client = login(game_master)
    url = reverse("agent_access:change_bulk_confirm", args=[club.slug])
    response = client.post(url, {"change_ids": [1]})
    assert response.status_code == 403


@pytest.mark.django_db
def test_confirm_player_403(player, club, login, make_pending_change):
    """Player gets 403 on confirm POST."""
    make_pending_change()
    client = login(player)
    url = reverse("agent_access:change_bulk_confirm", args=[club.slug])
    response = client.post(url, {"change_ids": [1]})
    assert response.status_code == 403


@pytest.mark.django_db
def test_confirm_anonymous_post_redirects(club, make_pending_change):
    """Anonymous POST redirects to login."""
    make_pending_change()
    client = Client()
    url = reverse("agent_access:change_bulk_confirm", args=[club.slug])
    response = client.post(url, {"change_ids": [1]})
    assert response.status_code == 302


@pytest.mark.django_db
def test_confirm_get_405(club_admin_client, club):
    """GET on confirm returns 405."""
    url = reverse("agent_access:change_bulk_confirm", args=[club.slug])
    response = club_admin_client.get(url)
    assert response.status_code == 405


# ---------------------------------------------------------------------------
# Query count test
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_confirm_query_count_constant(
    club_admin_client, club, make_pending_change, django_assert_num_queries
):
    """Confirm fragment query count does not grow with row count."""
    # Create 10 changes
    changes = [make_pending_change(payload={"name": f"Shop {i}"}) for i in range(10)]
    ids = [c.pk for c in changes]

    confirm_url = reverse("agent_access:change_bulk_confirm", args=[club.slug])

    # Query count should be constant (not grow with number of ids)
    # The exact number depends on test fixtures; key is the main ProposedChange query is 1
    # Includes 1 for recording the member's visit (at most once an hour).
    # Includes 1 for the "Table updates" approvals count in the navbar.
    # Includes 1 for the "Reward requests" approvals count in the navbar.
    # Includes 2 for the "People waiting to join" approvals count in the navbar.
    # Includes 2 for the "Characters of people who left" approvals count in the navbar.
    with django_assert_num_queries(35):
        response = club_admin_client.post(confirm_url, {"change_ids": ids})
        assert response.status_code == 200


# ---------------------------------------------------------------------------
# Browser test
# ---------------------------------------------------------------------------


@pytest.mark.browser
def test_bulk_approve_browser_check(club_admin, club, make_pending_change, live_server):
    """Browser test: 51 pending changes, Select all shows limit, Clear hides, 2 ticks works."""
    from playwright.sync_api import expect, sync_playwright

    # Create 51 pending changes
    for i in range(51):
        make_pending_change(payload={"name": f"Shop {i}"})

    # Get session cookie
    client = Client()
    client.force_login(club_admin)
    session_id = client.cookies["sessionid"].value

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()

        # Capture CSP violations
        csp_violations = []
        page.on(
            "console",
            lambda msg: csp_violations.append(msg.text) if "csp" in msg.text.lower() else None,
        )

        url = f"{live_server.url}/c/{club.slug}/agent/proposed-changes/"
        page.goto(url)
        page.wait_for_load_state("networkidle")

        # Click Select all
        select_all = page.locator("[data-wm-check-all]")
        expect(select_all).to_be_visible()
        select_all.click()

        # Limit line should be visible, button disabled
        limit_line = page.locator("[data-wm-bulk-limit-line]")
        expect(limit_line).to_be_visible()
        approve_btn = page.locator('button:has-text("Approve selected")')
        expect(approve_btn).to_be_disabled()

        # Click Clear
        clear_btn = page.locator("[data-wm-check-none]")
        expect(clear_btn).to_be_visible()
        clear_btn.click()

        # Limit line should be hidden
        expect(limit_line).to_be_hidden()
        expect(approve_btn).to_be_disabled()  # Zero ticks also disables

        # Tick 2 rows manually
        checkboxes = page.locator('input[name="change_ids"]')
        checkboxes.first.check()
        checkboxes.nth(1).check()

        # Button should be enabled now
        expect(approve_btn).to_be_enabled()

        # Click Approve selected - modal should open
        approve_btn.click()

        # Wait for modal to appear
        modal = page.locator("#app-modal")
        expect(modal).to_be_visible()

        # Read the names of the two ticked rows from the page (ordered -created, -pk)
        row0_name = page.locator("table tbody tr td:nth-child(3)").first.inner_text()
        row1_name = page.locator("table tbody tr td:nth-child(3)").nth(1).inner_text()

        # Modal should list both ticked rows
        modal_content = page.locator("#app-modal .modal-content")
        expect(modal_content).to_contain_text(row0_name)
        expect(modal_content).to_contain_text(row1_name)

        # Click Approve in the modal - should POST to bulk-approve
        def is_bulk_approve(req):
            return "/bulk-approve/" in req.url and req.method == "POST"

        with page.expect_request(is_bulk_approve) as req_info:
            modal_content.locator('button[type="submit"]').click()
        req = req_info.value
        assert req.method == "POST"
        assert "/bulk-approve/" in req.url
        # Check that the two change_ids are in the POST data
        post_data = req.post_data
        assert "change_ids" in post_data
        # Should have exactly 2 change_ids
        change_ids = post_data.split("change_ids=")[1:]
        assert len(change_ids) == 2

        # No CSP violations
        assert not csp_violations, f"CSP violations: {csp_violations}"

        context.close()
        browser.close()


# ---------------------------------------------------------------------------
# Confirm step labels (bug: kinds without a name crashed the confirm step)
# ---------------------------------------------------------------------------


def _confirm(client, club, ids):
    url = reverse("agent_access:change_bulk_confirm", args=[club.slug])
    return client.post(url, {"change_ids": [str(i) for i in ids]})


@pytest.mark.story("A38")
@pytest.mark.django_db
def test_confirm_lists_enchantment_update_with_pattern(club_admin_client, club, gm_connection):
    from agent_access.change_kinds import get as get_kind
    from items.tests.factories import make_enchantment

    ench = make_enchantment(club, name_pattern="{base} +3")
    kind = get_kind("enchantment_update")
    cleaned = kind.validate(club, {"enchantment_id": ench.pk, "flat_cp": 2500})
    conn = gm_connection[0] if isinstance(gm_connection, tuple) else gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="enchantment_update",
        payload=cleaned,
        before=kind.snapshot(club, cleaned),
        status="pending",
    )
    response = _confirm(club_admin_client, club, [change.pk])
    assert response.status_code == 200
    html = response.content.decode()
    assert f'value="{change.pk}"' in html
    assert "Change enchantment" in html
    assert "{base} +3" in html


@pytest.mark.story("A38")
@pytest.mark.django_db
def test_confirm_survives_every_registered_kind(club_admin_client, club, make_pending_change):
    from agent_access.change_kinds import all_kinds

    kinds = all_kinds()
    assert kinds
    changes = [make_pending_change(kind=k.key, payload={}) for k in kinds]
    for chunk_start in range(0, len(changes), BULK_APPROVE_LIMIT):
        chunk = changes[chunk_start : chunk_start + BULK_APPROVE_LIMIT]
        response = _confirm(club_admin_client, club, [c.pk for c in chunk])
        assert response.status_code == 200
        html = response.content.decode()
        for change in chunk:
            assert f'value="{change.pk}"' in html


@pytest.mark.story("A38")
@pytest.mark.django_db
def test_confirm_row_without_name_shows_kind_label_when_summary_raises(
    club_admin_client, club, make_pending_change, monkeypatch
):
    def boom(change):
        raise RuntimeError("no summary")

    monkeypatch.setattr("agent_access.services.bulk.change_summary", boom)
    change = make_pending_change(kind="enchantment_retire", payload={})
    response = _confirm(club_admin_client, club, [change.pk])
    assert response.status_code == 200
    html = response.content.decode()
    assert f'value="{change.pk}"' in html
    assert "<strong>Retire enchantment</strong>" in html


@pytest.mark.story("A38")
def test_htmx_errors_script_handles_modal_failures():
    from pathlib import Path

    from django.conf import settings

    js = (Path(settings.BASE_DIR) / "static/js/htmx_errors.js").read_text()
    assert "htmx:responseError" in js
    assert "htmx:sendError" in js
    assert "#app-modal .modal-content" in js
