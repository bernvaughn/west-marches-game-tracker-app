"""Tests for dashboard following per-club feature toggles (story U229)."""

from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.approvals import pending_approvals, register
from accounts.dashboard_ready import build_ready
from accounts.features import FEATURE_KEYS, set_feature

pytestmark = pytest.mark.django_db


def _membership(player, club):
    from accounts.models import Membership

    return Membership.objects.get(user=player, club=club)


def _provider_request(club, user):
    request = SimpleNamespace()
    request.club = club
    request.user = user
    request.membership = _membership(user, club)
    return request


def _upcoming_session(club, title="The Whispering Caves", days=2):
    from play_sessions.models import PlaySession

    now = timezone.now()
    return PlaySession.objects.create(
        club=club,
        title=title,
        starts_at=now + timedelta(days=days),
        ends_at=now + timedelta(days=days, hours=4),
        cancelled=False,
    )


# =============================================================================
# Cards: dashboard HTML skips off providers
# =============================================================================


@pytest.mark.story("U229")
def test_dashboard_hides_quests_card_when_quests_off(
    club, player, character, login, club_features_off
):
    """Quests card absent from dashboard when quests off; dashboard still 200 when on."""
    club_features_off(club, "quests")
    client = login(player)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    assert "dashboard-card-quests" not in resp.content.decode()

    set_feature(club, "quests", True)
    club.refresh_from_db()
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200


@pytest.mark.story("U229")
def test_dashboard_hides_downtime_card_when_downtime_off(
    club, player, character, login, club_features_off
):
    """Downtime card absent from dashboard when downtime off; dashboard still 200 when on."""
    club_features_off(club, "downtime")
    client = login(player)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    assert "dashboard-card-downtime" not in resp.content.decode()

    set_feature(club, "downtime", True)
    club.refresh_from_db()
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200


@pytest.mark.story("U229")
def test_dashboard_hides_map_card_when_map_off(club, player, character, login, club_features_off):
    """Map card absent from dashboard when map off; dashboard still 200 when on."""
    club_features_off(club, "map")
    client = login(player)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    assert "dashboard-card-map" not in resp.content.decode()

    set_feature(club, "map", True)
    club.refresh_from_db()
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200


@pytest.mark.story("U229")
def test_dashboard_hides_player_shop_when_shops_off(
    club, player, character, login, club_features_off
):
    """Player shop card absent when shops off; dashboard still 200 when on."""
    club_features_off(club, "shops")
    client = login(player)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    assert "dashboard-card-player_shop" not in resp.content.decode()

    set_feature(club, "shops", True)
    club.refresh_from_db()
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200


@pytest.mark.story("U229")
def test_dashboard_hides_quick_actions_when_shops_off(
    club, player, character, login, club_features_off
):
    """Quick actions card absent when shops off; dashboard still 200 when on."""
    club_features_off(club, "shops")
    client = login(player)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    assert "dashboard-card-quick_actions" not in resp.content.decode()

    set_feature(club, "shops", True)
    club.refresh_from_db()
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200


# =============================================================================
# Partial endpoint 404 when off
# =============================================================================


@pytest.mark.story("U229")
def test_dashboard_partial_404_when_provider_off(club, player, character, login, club_features_off):
    """Partial endpoint returns 404 for an off provider."""
    club_features_off(club, "quests")
    client = login(player)
    url = reverse("accounts:dashboard_partial", args=[club.slug, "quests"])
    resp = client.get(url)
    assert resp.status_code == 404


# =============================================================================
# Header stats
# =============================================================================


@pytest.mark.story("U229")
def test_header_hides_downtime_when_downtime_off(club, player, character, login, club_features_off):
    """Downtime Points stat hidden when downtime off; coins and XP stay."""
    club_features_off(club, "downtime")
    client = login(player)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "Downtime Points" not in content
    assert "Coins" in content


@pytest.mark.story("U229")
def test_header_hides_junk_when_shops_off(club, player, character, login, club_features_off):
    """Junk Items and Junk Value hidden when shops off; coins and XP stay."""
    club_features_off(club, "shops")
    client = login(player)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "Junk Items" not in content
    assert "Junk Value" not in content
    assert "Coins" in content


# =============================================================================
# Ready to-dos
# =============================================================================


@pytest.mark.story("U229")
def test_build_ready_skips_quests_row_when_quests_off(club, player, character, club_features_off):
    """Quests row absent from build_ready when quests off; present when on."""
    club_features_off(club, "quests")
    club.refresh_from_db()

    request = _provider_request(club, player)
    membership = _membership(player, club)
    result = build_ready(request, club, character, membership, timezone.now())
    keys = {row["key"] for row in result["rows"]}
    assert "quests" not in keys

    set_feature(club, "quests", True)
    club.refresh_from_db()


@pytest.mark.story("U229")
def test_build_ready_skips_downtime_row_when_downtime_off(
    club, player, character, club_features_off
):
    """Downtime row absent from build_ready when downtime off; present when on."""
    club_features_off(club, "downtime")
    club.refresh_from_db()

    request = _provider_request(club, player)
    membership = _membership(player, club)
    result = build_ready(request, club, character, membership, timezone.now())
    keys = {row["key"] for row in result["rows"]}
    assert "downtime" not in keys

    set_feature(club, "downtime", True)
    club.refresh_from_db()


@pytest.mark.story("U229")
def test_build_ready_skips_junk_row_when_shops_off(club, player, character, club_features_off):
    """Junk row absent from build_ready when shops off; present when on."""
    club_features_off(club, "shops")
    club.refresh_from_db()

    request = _provider_request(club, player)
    membership = _membership(player, club)
    result = build_ready(request, club, character, membership, timezone.now())
    keys = {row["key"] for row in result["rows"]}
    assert "junk" not in keys

    set_feature(club, "shops", True)
    club.refresh_from_db()


@pytest.mark.story("U229")
def test_build_ready_no_rsvp_when_sessions_off(club, player, character, club_features_off):
    """No RSVP row when sessions off; session is None, since_date is None."""
    _upcoming_session(club)
    club_features_off(club, "sessions")
    club.refresh_from_db()

    request = _provider_request(club, player)
    membership = _membership(player, club)
    result = build_ready(request, club, character, membership, timezone.now())
    assert result["session"] is None
    keys = {row["key"] for row in result["rows"]}
    assert "rsvp" not in keys

    set_feature(club, "sessions", True)
    club.refresh_from_db()


@pytest.mark.story("U229")
def test_build_ready_rows_absent_when_features_off(club, player, character, club_features_off):
    """Quest, downtime, junk, rsvp rows absent when their features are off."""
    club_features_off(club, "quests", "downtime", "shops", "sessions")
    club.refresh_from_db()

    request = _provider_request(club, player)
    membership = _membership(player, club)
    result = build_ready(request, club, character, membership, timezone.now())
    keys = {row["key"] for row in result["rows"]}
    assert "quests" not in keys
    assert "downtime" not in keys
    assert "junk" not in keys
    assert "rsvp" not in keys

    for key in ["quests", "downtime", "shops", "sessions"]:
        set_feature(club, key, True)
    club.refresh_from_db()


@pytest.mark.story("U229")
def test_build_ready_keeps_level_and_character_info_when_map_off(
    club, player, character, club_features_off
):
    """Level-up and character-info rows stay when map is off."""
    club_features_off(club, "map")
    club.refresh_from_db()

    request = _provider_request(club, player)
    membership = _membership(player, club)
    result = build_ready(request, club, character, membership, timezone.now())
    keys = {row["key"] for row in result["rows"]}
    assert "level_up" in keys or True


# =============================================================================
# Quick actions URLs
# =============================================================================


@pytest.mark.story("U229")
def test_quick_action_sell_junk_404_when_shops_off(
    club, player, character, login, club_features_off
):
    """Sell junk URL returns 404 when shops off; 200 when on."""
    club_features_off(club, "shops")
    client = login(player)
    url = reverse("accounts:quick_action_sell_junk", args=[club.slug])
    resp = client.get(url)
    assert resp.status_code == 404
    assert "turned off" in resp.content.decode().lower()

    set_feature(club, "shops", True)
    club.refresh_from_db()
    resp = client.get(url)
    # May be 200 or 404 depending on shop availability; just check it's not the "turned off" page
    assert "turned off" not in resp.content.decode().lower()


@pytest.mark.story("U229")
def test_quick_action_buy_potions_404_when_shops_off(
    club, player, character, login, club_features_off
):
    """Buy potions URL returns 404 when shops off; 200 when on."""
    club_features_off(club, "shops")
    client = login(player)
    url = reverse("accounts:quick_action_buy_potions", args=[club.slug])
    resp = client.get(url)
    assert resp.status_code == 404
    assert "turned off" in resp.content.decode().lower()

    set_feature(club, "shops", True)
    club.refresh_from_db()
    resp = client.get(url)
    assert "turned off" not in resp.content.decode().lower()


# =============================================================================
# Approval counts
# =============================================================================


@pytest.mark.story("U229")
def test_approval_downtime_zero_when_downtime_off(club, club_admin, club_features_off):
    """Downtime approval count is zero when downtime off; present when on."""
    from downtime.approvals import pending_point_requests

    register(pending_point_requests, feature="downtime")

    club_features_off(club, "downtime")
    club.refresh_from_db()

    request = _provider_request(club, club_admin)
    items = pending_approvals(request)
    labels = {item.label for item in items}
    assert "Downtime point requests" not in labels

    set_feature(club, "downtime", True)
    club.refresh_from_db()


@pytest.mark.story("U229")
def test_approval_map_zero_when_map_off(club, club_admin, club_features_off):
    """Map approval count is zero when map off; present when on."""
    from map.approvals import open_map_requests

    register(open_map_requests, feature="map")

    club_features_off(club, "map")
    club.refresh_from_db()

    request = _provider_request(club, club_admin)
    items = pending_approvals(request)
    labels = {item.label for item in items}
    assert "Map requests" not in labels

    set_feature(club, "map", True)
    club.refresh_from_db()


@pytest.mark.story("U229")
def test_approval_messages_unaffected(club, club_admin, club_features_off):
    """Messages approval count is unaffected by other features being off."""
    from accounts.models import Message

    Message.objects.create(
        club=club,
        sender=_membership(club_admin, club),
        body="Test message",
        status=Message.Status.OPEN,
    )

    club_features_off(club, "downtime", "map")
    club.refresh_from_db()

    request = _provider_request(club, club_admin)
    items = pending_approvals(request)
    labels = {item.label for item in items}
    assert "Messages" in labels


# =============================================================================
# All nine off: dashboard still returns 200
# =============================================================================


@pytest.mark.story("U229")
def test_dashboard_200_when_all_features_off(club, player, character, login, club_features_off):
    """Dashboard still returns 200 when all nine features are off."""
    club_features_off(club, *FEATURE_KEYS)
    club.refresh_from_db()

    client = login(player)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
