"""Tests for forwarding a club feature request to site admins (A34b)."""

import pytest
from django.test import override_settings
from django.urls import reverse

from accounts.models import SiteFeedback
from agent_access.models import ProposedChange, TokenAuditLog
from agent_access.services.site_feedback import (
    AlreadySent,
    NotForwardable,
    RateLimited,
    forward_to_site_admins,
)

_RATELIMIT_CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "agent-forward-to-site-admins-tests",
    }
}


@pytest.fixture(autouse=True)
def _empty_ratelimit_store():
    """Empty this file's private rate-limit store after each test.

    An unnamed LocMemCache shares one process-wide store, so counters left at the
    limit would reach the next test on the same worker (user pks are reused).
    """
    yield
    with override_settings(CACHES=_RATELIMIT_CACHES):
        from django.core.cache import cache

        cache.clear()


pytestmark = [pytest.mark.django_db]


# ---------------------------------------------------------------------------
# Service function tests
# ---------------------------------------------------------------------------


def test_forward_creates_site_feedback(gm_connection, club, club_admin):
    """forward_to_site_admins creates a SiteFeedback with correct fields."""
    _, secret = gm_connection

    # Create a feature request proposal
    payload = {
        "text": "Add a per-option hidden flag to container slots.",
        "related_tool": "propose_shop",
    }
    change = ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="feature_request",
        payload=payload,
        note="Please consider this.",
        status=ProposedChange.Status.PENDING,
    )

    feedback = forward_to_site_admins(change, club_admin)

    assert feedback.kind == SiteFeedback.Kind.FEATURE
    assert feedback.source == SiteFeedback.Source.AGENT
    assert feedback.user == club_admin
    assert feedback.club == club
    assert "Add a per-option hidden flag to container slots." in feedback.body
    assert "Note: Please consider this." in feedback.body
    assert "Related tool: propose_shop" in feedback.body
    assert f"Forwarded from club proposal #{change.pk}" in feedback.body

    # Change is updated
    change.refresh_from_db()
    assert change.site_feedback == feedback
    assert change.site_feedback_sent_at == feedback.created
    assert change.status == ProposedChange.Status.PENDING  # status unchanged


def test_forward_approved_feature_request(gm_connection, club, club_admin):
    """Works on approved feature requests too."""
    _, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="feature_request",
        payload={"text": "Approved feature request.", "related_tool": ""},
        note="",
        status=ProposedChange.Status.APPROVED,
    )

    feedback = forward_to_site_admins(change, club_admin)

    assert feedback.kind == SiteFeedback.Kind.FEATURE
    change.refresh_from_db()
    assert change.site_feedback == feedback
    assert change.status == ProposedChange.Status.APPROVED  # status unchanged


def test_forward_rejected_feature_request(gm_connection, club, club_admin):
    """Works on rejected feature requests too."""
    _, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="feature_request",
        payload={"text": "Rejected feature request.", "related_tool": ""},
        note="",
        status=ProposedChange.Status.REJECTED,
    )

    feedback = forward_to_site_admins(change, club_admin)

    assert feedback.kind == SiteFeedback.Kind.FEATURE
    change.refresh_from_db()
    assert change.site_feedback == feedback
    assert change.status == ProposedChange.Status.REJECTED  # status unchanged


def test_forward_refuses_non_feature_request(gm_connection, club, club_admin):
    """Refuses non-feature_request kinds (e.g., shop_create, item)."""
    _, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="shop_create",
        payload={"name": "A Shop"},
        status=ProposedChange.Status.PENDING,
    )

    with pytest.raises(NotForwardable):
        forward_to_site_admins(change, club_admin)


def test_forward_refuses_child_proposal(gm_connection, club, club_admin):
    """Refuses proposals with a parent (bundle children)."""
    _, secret = gm_connection

    parent = ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="feature_request",
        payload={"text": "Parent"},
        status=ProposedChange.Status.PENDING,
    )
    child = ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="feature_request",
        payload={"text": "Child"},
        parent=parent,
        status=ProposedChange.Status.PENDING,
    )

    with pytest.raises(NotForwardable):
        forward_to_site_admins(child, club_admin)


def test_forward_refuses_already_sent(gm_connection, club, club_admin):
    """Second forward raises AlreadySent and does not create new feedback."""
    _, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="feature_request",
        payload={"text": "Test feature request.", "related_tool": ""},
        note="",
        status=ProposedChange.Status.PENDING,
    )

    # First forward
    feedback1 = forward_to_site_admins(change, club_admin)

    # Second forward should raise
    with pytest.raises(AlreadySent) as exc_info:
        forward_to_site_admins(change, club_admin)

    assert exc_info.value.sent_at == feedback1.created

    # Only one SiteFeedback created
    assert SiteFeedback.objects.filter(club=club).count() == 1

    # Proposal status unchanged
    change.refresh_from_db()
    assert change.site_feedback == feedback1


def test_forward_rate_limited(gm_connection, club, club_admin):
    """Rate limit is enforced (shared with footer form and tool)."""
    _, secret = gm_connection

    with override_settings(CACHES=_RATELIMIT_CACHES):
        from django.core.cache import cache

        cache.clear()

        # Exhaust the rate limit (10 per hour)
        for i in range(10):
            change = ProposedChange.objects.create(
                club=club,
                connection=gm_connection[0],
                kind="feature_request",
                payload={"text": f"Request {i}", "related_tool": ""},
                status=ProposedChange.Status.PENDING,
            )
            forward_to_site_admins(change, club_admin)

        # 11th should be rate limited
        change = ProposedChange.objects.create(
            club=club,
            connection=gm_connection[0],
            kind="feature_request",
            payload={"text": "Request 11", "related_tool": ""},
            status=ProposedChange.Status.PENDING,
        )

        with pytest.raises(RateLimited) as exc_info:
            forward_to_site_admins(change, club_admin)

        assert exc_info.value.minutes >= 1

        # No new SiteFeedback created for the rate-limited one
        assert SiteFeedback.objects.filter(club=club).count() == 10

        # The rate-limited change is NOT marked as sent
        change.refresh_from_db()
        assert change.site_feedback_sent_at is None
        assert change.site_feedback is None


def test_forward_already_sent_check_before_rate_limit(gm_connection, club, club_admin):
    """Already sent check happens before rate limit (no slot consumed)."""
    _, secret = gm_connection

    with override_settings(CACHES=_RATELIMIT_CACHES):
        from django.core.cache import cache

        cache.clear()

        change = ProposedChange.objects.create(
            club=club,
            connection=gm_connection[0],
            kind="feature_request",
            payload={"text": "Test", "related_tool": ""},
            status=ProposedChange.Status.PENDING,
        )

        # First forward (uses 1 slot)
        forward_to_site_admins(change, club_admin)

        # Try to forward again immediately - should get AlreadySent, not consume a slot
        with pytest.raises(AlreadySent):
            forward_to_site_admins(change, club_admin)

        # Now exhaust the remaining 9 slots with other changes
        for i in range(9):
            c = ProposedChange.objects.create(
                club=club,
                connection=gm_connection[0],
                kind="feature_request",
                payload={"text": f"Other {i}", "related_tool": ""},
                status=ProposedChange.Status.PENDING,
            )
            forward_to_site_admins(c, club_admin)

        # 11th new change should be rate limited
        c = ProposedChange.objects.create(
            club=club,
            connection=gm_connection[0],
            kind="feature_request",
            payload={"text": "Rate limited", "related_tool": ""},
            status=ProposedChange.Status.PENDING,
        )
        with pytest.raises(RateLimited):
            forward_to_site_admins(c, club_admin)


def test_forward_body_truncated_over_2000(gm_connection, club, club_admin):
    """Long text is truncated but footer link is kept."""
    _, secret = gm_connection

    long_text = "x" * 5000
    change = ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="feature_request",
        payload={"text": long_text, "related_tool": ""},
        note="A note",
        status=ProposedChange.Status.PENDING,
    )

    feedback = forward_to_site_admins(change, club_admin)

    # Body should be <= 2000 (FeedbackForm max_length)
    assert len(feedback.body) <= 2000
    # Footer link should be present
    assert f"Forwarded from club proposal #{change.pk}" in feedback.body


def test_forward_writes_audit_log(gm_connection, club, club_admin):
    """Audit log entry is written with correct metadata."""
    _, secret = gm_connection

    payload = {"text": "Audit test", "related_tool": "propose_shop"}
    change = ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="feature_request",
        payload=payload,
        status=ProposedChange.Status.PENDING,
    )

    feedback = forward_to_site_admins(change, club_admin)

    audit = TokenAuditLog.objects.filter(
        connection=change.connection,
        metadata__site_feedback_id=feedback.pk,
    ).latest("timestamp")

    assert audit.action == TokenAuditLog.Action.FEATURE_REQUEST
    assert audit.metadata["site_feedback_id"] == feedback.pk
    assert audit.metadata["forwarded_from_proposed_change"] == change.pk
    assert audit.metadata["target"] == f"accounts.sitefeedback:{feedback.pk}"
    assert audit.user == club_admin


# ---------------------------------------------------------------------------
# View tests
# ---------------------------------------------------------------------------


def test_forward_button_visible_on_pending_feature_request(gm_connection, club, club_admin, login):
    """Button shows on pending feature_request."""
    _, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="feature_request",
        payload={"text": "Test feature", "related_tool": ""},
        status=ProposedChange.Status.PENDING,
    )

    client = login(club_admin)
    url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    response = client.get(url)

    assert response.status_code == 200
    assert b"Site admins" in response.content
    assert b"Send to site admins" in response.content
    assert b"Use this if the request needs the app" in response.content


def test_forward_button_visible_on_approved_feature_request(gm_connection, club, club_admin, login):
    """Button shows on approved feature_request."""
    _, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="feature_request",
        payload={"text": "Test feature", "related_tool": ""},
        status=ProposedChange.Status.APPROVED,
    )

    client = login(club_admin)
    url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    response = client.get(url)

    assert response.status_code == 200
    assert b"Site admins" in response.content
    assert b"Send to site admins" in response.content


def test_forward_button_visible_on_rejected_feature_request(gm_connection, club, club_admin, login):
    """Button shows on rejected feature_request."""
    _, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="feature_request",
        payload={"text": "Test feature", "related_tool": ""},
        status=ProposedChange.Status.REJECTED,
    )

    client = login(club_admin)
    url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    response = client.get(url)

    assert response.status_code == 200
    assert b"Site admins" in response.content
    assert b"Send to site admins" in response.content


def test_forward_button_not_on_other_kinds(gm_connection, club, club_admin, login):
    """Button does not show on non-feature_request kinds."""
    _, secret = gm_connection

    for kind in ["shop_create", "item", "downtime_action", "bundle"]:
        if kind == "item":
            payload = {"name": "x", "text": "x"}
        else:
            payload = {"name": "Test"}

        change = ProposedChange.objects.create(
            club=club,
            connection=gm_connection[0],
            kind=kind,
            payload=payload,
            status=ProposedChange.Status.PENDING,
        )

        client = login(club_admin)
        url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
        response = client.get(url)

        assert b"Site admins" not in response.content, f"Button shown for {kind}"

        change.delete()


def test_forward_post_creates_feedback(gm_connection, club, club_admin, login):
    """POST to forward URL creates SiteFeedback and redirects."""
    _, secret = gm_connection

    payload = {"text": "Test feature", "related_tool": "propose_shop"}
    change = ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="feature_request",
        payload=payload,
        note="Please add this.",
        status=ProposedChange.Status.PENDING,
    )

    client = login(club_admin)
    url = reverse("agent_access:change_send_to_site_admins", args=[club.slug, change.pk])
    response = client.post(url)

    assert response.status_code == 302
    assert response.url == reverse("agent_access:change_detail", args=[club.slug, change.pk])

    feedback = SiteFeedback.objects.get()
    assert feedback.kind == SiteFeedback.Kind.FEATURE
    assert feedback.source == SiteFeedback.Source.AGENT
    assert feedback.user == club_admin
    assert "Test feature" in feedback.body
    assert "Note: Please add this." in feedback.body
    assert "Related tool: propose_shop" in feedback.body
    assert f"Forwarded from club proposal #{change.pk}" in feedback.body

    change.refresh_from_db()
    assert change.site_feedback == feedback
    assert change.status == ProposedChange.Status.PENDING


def test_forward_post_already_sent_shows_message(gm_connection, club, club_admin, login):
    """Second POST shows 'already sent' message, no new feedback."""
    _, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="feature_request",
        payload={"text": "Test feature", "related_tool": ""},
        status=ProposedChange.Status.PENDING,
    )

    client = login(club_admin)
    url = reverse("agent_access:change_send_to_site_admins", args=[club.slug, change.pk])

    # First POST
    response = client.post(url)
    assert response.status_code == 302

    # Second POST
    response = client.post(url)
    assert response.status_code == 302

    # Only one feedback
    assert SiteFeedback.objects.count() == 1

    # Check page shows "already sent"
    detail_url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    response = client.get(detail_url)
    assert b"Already sent" in response.content or b"already sent" in response.content.lower()


def test_forward_post_rate_limited(gm_connection, club, club_admin, login):
    """POST when rate limited shows error, no feedback created."""
    _, secret = gm_connection

    with override_settings(CACHES=_RATELIMIT_CACHES):
        from django.core.cache import cache

        cache.clear()

        # Exhaust rate limit
        for i in range(10):
            c = ProposedChange.objects.create(
                club=club,
                connection=gm_connection[0],
                kind="feature_request",
                payload={"text": f"Request {i}", "related_tool": ""},
                status=ProposedChange.Status.PENDING,
            )
            forward_to_site_admins(c, club_admin)

        # Create a new one to try forwarding
        change = ProposedChange.objects.create(
            club=club,
            connection=gm_connection[0],
            kind="feature_request",
            payload={"text": "Rate limited", "related_tool": ""},
            status=ProposedChange.Status.PENDING,
        )

        client = login(club_admin)
        url = reverse("agent_access:change_send_to_site_admins", args=[club.slug, change.pk])
        response = client.post(url)

        assert response.status_code == 302
        # Should show error message
        detail_url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
        response = client.get(detail_url)
        assert b"Try again" in response.content or b"rate limit" in response.content.lower()

        # Change not marked as sent
        change.refresh_from_db()
        assert change.site_feedback_sent_at is None


def test_forward_post_non_admin_403(gm_connection, club, game_master, login):
    """Game master (non-admin) gets 403."""
    _, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="feature_request",
        payload={"text": "Test feature", "related_tool": ""},
        status=ProposedChange.Status.PENDING,
    )

    client = login(game_master)
    url = reverse("agent_access:change_send_to_site_admins", args=[club.slug, change.pk])
    response = client.post(url)

    assert response.status_code == 403
    assert SiteFeedback.objects.count() == 0


def test_forward_post_other_club_404(
    gm_connection, other_club_gm_connection, other_club, club_admin, login
):
    """Admin of another club gets 404 (club_get_object_or_404)."""
    _, secret = gm_connection
    other_conn, _ = other_club_gm_connection

    change = ProposedChange.objects.create(
        club=other_club,
        connection=other_conn,
        kind="feature_request",
        payload={"text": "Test feature", "related_tool": ""},
        status=ProposedChange.Status.PENDING,
    )

    client = login(club_admin)
    url = reverse("agent_access:change_send_to_site_admins", args=[other_club.slug, change.pk])
    response = client.post(url)

    assert response.status_code == 404
    assert SiteFeedback.objects.count() == 0


def test_forward_shows_sent_on_page_after_success(gm_connection, club, club_admin, login):
    """Page shows 'Sent on...' after successful forward."""
    _, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="feature_request",
        payload={"text": "Test feature", "related_tool": ""},
        status=ProposedChange.Status.PENDING,
    )

    client = login(club_admin)
    url = reverse("agent_access:change_send_to_site_admins", args=[club.slug, change.pk])
    client.post(url)

    detail_url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    response = client.get(detail_url)

    assert b"Sent to the site admins on" in response.content
    assert b"Send to site admins" not in response.content  # button hidden


# ---------------------------------------------------------------------------
# SiteFeedback admin changelist smoke test
# ---------------------------------------------------------------------------


def test_site_feedback_appears_in_admin_changelist(
    gm_connection, club, club_admin, login, site_admin
):
    """Forwarded feedback appears in /site/feedback/ list for site admins."""
    _, secret = gm_connection

    change = ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0],
        kind="feature_request",
        payload={"text": "Test feature for admin", "related_tool": ""},
        status=ProposedChange.Status.PENDING,
    )

    forward_to_site_admins(change, club_admin)

    client = login(site_admin)
    url = reverse("site_feedback")
    response = client.get(url)

    assert response.status_code == 200
    assert b"Test feature for admin" in response.content
    assert b"agent" in response.content.lower()  # source shows as agent
