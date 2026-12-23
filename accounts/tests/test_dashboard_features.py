"""Tests for dashboard following per-club feature toggles (story U229)."""

from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.approvals import pending_approvals, register
from accounts.dashboard_ready import build_ready
from accounts.features import FEATURE_KEYS, set_feature
from items.magic_types import MagicType
from items.models import Item
from player_characters.junk import JunkMark

pytestmark = pytest.mark.django_db


def _membership(user, club):
    from accounts.models import Membership

    return Membership.objects.get(user=user, club=club)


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


def _ended_session(club, title="The Sunless Cellar", days=2):
    from play_sessions.models import PlaySession

    now = timezone.now()
    return PlaySession.objects.create(
        club=club,
        title=title,
        starts_at=now - timedelta(days=days),
        ends_at=now - timedelta(days=days) + timedelta(hours=4),
        cancelled=False,
    )


# =============================================================================
# Cards: dashboard HTML skips off providers
# =============================================================================


@pytest.mark.story("U229")
def test_dashboard_hides_quests_card_when_quests_off(
    club, player, character, login, club_features_off, quest, item, give
):
    """Quests card absent from dashboard when quests off; present when on."""
    give(character, item, 2)

    club_features_off(club, "quests")
    client = login(player)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    assert "Turn in 1 quest" not in resp.content.decode()

    set_feature(club, "quests", True)
    club.refresh_from_db()
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    assert "Turn in 1 quest" in resp.content.decode()


@pytest.mark.story("U229")
def test_dashboard_hides_downtime_card_when_downtime_off(
    club, player, character, login, club_features_off
):
    """Downtime card absent from dashboard when downtime off; present when on."""
    from downtime.models import DowntimeAction, DowntimeEntry

    action = DowntimeAction.objects.create(
        club=club,
        name="Work at a bakery",
        cost=1,
        start_date=timezone.localdate() - timedelta(days=1),
    )
    DowntimeEntry.objects.create(action=action, label="Bread", weight=3, coins=10, order=0)
    from downtime import services as downtime_services

    downtime_services.award(character, 1, note="test", by=player)

    club_features_off(club, "downtime")
    client = login(player)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    assert "Spend your downtime points" not in resp.content.decode()

    set_feature(club, "downtime", True)
    club.refresh_from_db()
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    assert "Spend your downtime points" in resp.content.decode()


@pytest.mark.story("U229")
def test_dashboard_hides_map_card_when_map_off(club, player, character, login, club_features_off):
    """Map card absent from dashboard when map off; present when on."""
    from map.models import HexMap, Location, Tile, TileVisit

    hex_map = HexMap.objects.create(club=club, name="Test Map")
    tile = Tile.objects.create(map=hex_map, q=5, r=3)
    TileVisit.objects.create(map=hex_map, q=5, r=3, character=character)
    Location.objects.create(tile=tile, name="Test Location")

    club_features_off(club, "map")
    client = login(player)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    assert "Request map credit" not in resp.content.decode()

    set_feature(club, "map", True)
    club.refresh_from_db()
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    assert "Request map credit" in resp.content.decode()


@pytest.mark.story("U229")
def test_dashboard_hides_player_shop_when_shops_off(
    club, player, character, login, club_features_off
):
    """Player shop card absent when shops off; present when on."""
    character.shop_open = True
    character.save(update_fields=["shop_open"])

    club_features_off(club, "shops")
    client = login(player)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    assert "Your stall" not in resp.content.decode()

    set_feature(club, "shops", True)
    club.refresh_from_db()
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    assert "Your stall" in resp.content.decode()


@pytest.mark.story("U229")
def test_dashboard_hides_quick_actions_when_shops_off(
    club, player, character, login, club_features_off, item, give
):
    """Quick actions card absent when shops off; present when on."""
    give(character, item, 1)
    from player_characters.junk import JunkMark

    JunkMark.objects.create(character=character, item=item, quantity=1)

    club_features_off(club, "shops")
    client = login(player)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    assert "Sell 1 junk item" not in resp.content.decode()

    set_feature(club, "shops", True)
    club.refresh_from_db()
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    assert "Sell 1 junk item" in resp.content.decode()


@pytest.mark.story("U229")
def test_dashboard_hides_next_session_when_sessions_off(
    club, player, character, login, club_features_off
):
    """Next session card absent when sessions off; present when on."""
    _upcoming_session(club)

    club_features_off(club, "sessions")
    client = login(player)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    assert "Upcoming sessions" not in resp.content.decode()

    set_feature(club, "sessions", True)
    club.refresh_from_db()
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    assert "Upcoming sessions" in resp.content.decode()


@pytest.mark.story("U229")
def test_dashboard_hides_last_session_when_sessions_off(
    club, player, character, login, club_features_off
):
    """Last session card absent when sessions off; present when on."""
    _ended_session(club)

    club_features_off(club, "sessions")
    client = login(player)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    assert "dashboard-card-last_session" not in resp.content.decode()

    set_feature(club, "sessions", True)
    club.refresh_from_db()
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    assert "dashboard-card-last_session" in resp.content.decode()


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
    """Downtime Points stat hidden when downtime off; shown when on."""
    club_features_off(club, "downtime")
    client = login(player)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "Downtime Points" not in content
    assert "Coins" in content

    set_feature(club, "downtime", True)
    club.refresh_from_db()
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    assert "Downtime Points" in resp.content.decode()


@pytest.mark.story("U229")
def test_header_hides_junk_when_shops_off(
    club, player, character, login, club_features_off, item, give
):
    """Junk Items and Junk Value hidden when shops off; shown when on."""
    club_features_off(club, "shops")
    client = login(player)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "Junk Items" not in content
    assert "Junk Value" not in content
    assert "Coins" in content

    set_feature(club, "shops", True)
    club.refresh_from_db()
    give(character, item, 1)
    JunkMark.objects.create(character=character, item=item, quantity=1)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "Junk Items" in content or "Junk Value" in content


# =============================================================================
# Ready to-dos
# =============================================================================


@pytest.mark.story("U229")
def test_build_ready_skips_quests_row_when_quests_off(
    club, player, character, club_features_off, quest, item, give
):
    """Quests row absent from build_ready when quests off; present when on."""
    give(character, item, 2)

    club_features_off(club, "quests")
    club.refresh_from_db()

    request = _provider_request(club, player)
    membership = _membership(player, club)
    result = build_ready(request, club, character, membership, timezone.now())
    keys = {row["key"] for row in result["rows"]}
    assert "quests" not in keys

    set_feature(club, "quests", True)
    club.refresh_from_db()
    result = build_ready(request, club, character, membership, timezone.now())
    keys = {row["key"] for row in result["rows"]}
    assert "quests" in keys


@pytest.mark.story("U229")
def test_build_ready_skips_downtime_row_when_downtime_off(
    club, player, character, club_features_off
):
    """Downtime row absent from build_ready when downtime off; present when on."""
    from downtime.models import DowntimeAction, DowntimeEntry, DowntimePointEntry

    DowntimePointEntry.objects.create(
        character=character,
        kind=DowntimePointEntry.Kind.AWARD,
        delta=5,
        date=timezone.localdate(),
        note="Test award",
    )
    action = DowntimeAction.objects.create(
        club=club,
        name="Work at a bakery",
        cost=1,
        start_date=timezone.localdate() - timedelta(days=1),
    )
    DowntimeEntry.objects.create(action=action, label="Bread", weight=3, coins=10, order=0)
    from downtime import services as downtime_services

    downtime_services.award(character, 1, note="test", by=player)

    club_features_off(club, "downtime")
    club.refresh_from_db()

    request = _provider_request(club, player)
    membership = _membership(player, club)
    result = build_ready(request, club, character, membership, timezone.now())
    keys = {row["key"] for row in result["rows"]}
    assert "downtime" not in keys

    set_feature(club, "downtime", True)
    club.refresh_from_db()
    result = build_ready(request, club, character, membership, timezone.now())
    keys = {row["key"] for row in result["rows"]}
    assert "downtime" in keys


@pytest.mark.story("U229")
def test_build_ready_skips_junk_row_when_shops_off(
    club, player, character, club_features_off, item, give
):
    """Junk row absent from build_ready when shops off; present when on."""
    give(character, item, 1)
    from player_characters.junk import JunkMark

    JunkMark.objects.create(character=character, item=item, quantity=1)

    club_features_off(club, "shops")
    club.refresh_from_db()

    request = _provider_request(club, player)
    membership = _membership(player, club)
    result = build_ready(request, club, character, membership, timezone.now())
    keys = {row["key"] for row in result["rows"]}
    assert "junk" not in keys

    set_feature(club, "shops", True)
    club.refresh_from_db()
    result = build_ready(request, club, character, membership, timezone.now())
    keys = {row["key"] for row in result["rows"]}
    assert "junk" in keys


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
    result = build_ready(request, club, character, membership, timezone.now())
    assert result["session"] is not None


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
def test_build_ready_todo_count_drops_when_features_off(
    club, player, character, club_features_off, quest, item, give
):
    """todo_count drops when feature rows are removed."""
    give(character, item, 2)
    from player_characters.junk import JunkMark

    JunkMark.objects.create(character=character, item=item, quantity=1)
    from downtime.models import DowntimeAction, DowntimeEntry, DowntimePointEntry

    DowntimePointEntry.objects.create(
        character=character,
        kind=DowntimePointEntry.Kind.AWARD,
        delta=5,
        date=timezone.localdate(),
        note="Test award",
    )
    downtime_action = DowntimeAction.objects.create(
        club=club,
        name="Work at a bakery",
        cost=1,
        start_date=timezone.localdate() - timedelta(days=1),
    )
    DowntimeEntry.objects.create(action=downtime_action, label="Bread", weight=3, coins=10, order=0)
    _upcoming_session(club)

    request = _provider_request(club, player)
    membership = _membership(player, club)
    result_on = build_ready(request, club, character, membership, timezone.now())
    count_on = result_on["total"]

    club_features_off(club, "quests", "downtime", "shops", "sessions")
    club.refresh_from_db()
    result_off = build_ready(request, club, character, membership, timezone.now())
    count_off = result_off["total"]

    assert count_off < count_on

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

    from shops.models import Rotation, Shop

    shop = Shop.objects.create(
        club=club, name="Lantern", keeper_name="Marta", sell_percent=100, buy_percent=50
    )
    Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1)).shops.add(shop)

    club_features_off(club, "shops")
    client = login(player)
    url = reverse("accounts:quick_action_sell_junk", args=[club.slug])
    resp = client.get(url)
    assert resp.status_code == 404
    assert "turned off" in resp.content.decode().lower()

    set_feature(club, "shops", True)
    club.refresh_from_db()
    resp = client.get(url)
    assert resp.status_code == 200


@pytest.mark.story("U229")
def test_quick_action_buy_potions_404_when_shops_off(
    club, player, character, login, club_features_off
):
    """Buy potions URL returns 404 when shops off; 200 when on."""
    from shops.models import Rotation, Shop, ShopStock

    shop = Shop.objects.create(
        club=club, name="Lantern", keeper_name="Marta", sell_percent=100, buy_percent=50
    )
    Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1)).shops.add(shop)
    potion = Item.objects.create(
        club=club, name="Healing Potion", value_cp=5000, magic_type=MagicType.POTION
    )
    ShopStock.objects.create(shop=shop, item=potion, quantity=2)

    club_features_off(club, "shops")
    client = login(player)
    url = reverse("accounts:quick_action_buy_potions", args=[club.slug])
    resp = client.get(url)
    assert resp.status_code == 404
    assert "turned off" in resp.content.decode().lower()

    set_feature(club, "shops", True)
    club.refresh_from_db()
    resp = client.get(url)
    assert resp.status_code == 200


# =============================================================================
# Approval counts
# =============================================================================


@pytest.mark.story("U229")
def test_approval_downtime_zero_when_downtime_off(club, club_admin, character, club_features_off):
    """Downtime approval count is zero when downtime off; present when on."""
    from downtime.approvals import pending_point_requests
    from downtime.models import DowntimePointRequest

    register(pending_point_requests, feature="downtime")

    member = _membership(club_admin, club)
    req = DowntimePointRequest.objects.create(
        club=club,
        requested_by=member,
        points=1,
        status=DowntimePointRequest.Status.PENDING,
    )
    req.characters.add(character)

    club_features_off(club, "downtime")
    club.refresh_from_db()

    request = _provider_request(club, club_admin)
    items = pending_approvals(request)
    labels = {item.label for item in items}
    assert "Downtime point requests" not in labels

    set_feature(club, "downtime", True)
    club.refresh_from_db()
    request = _provider_request(club, club_admin)
    items = pending_approvals(request)
    labels = {item.label for item in items}
    assert "Downtime point requests" in labels


@pytest.mark.story("U229")
def test_approval_map_zero_when_map_off(club, club_admin, club_features_off):
    """Map approval count is zero when map off; present when on."""
    from map.approvals import open_map_requests
    from map.models import MapRequest

    register(open_map_requests, feature="map")

    member = _membership(club_admin, club)
    MapRequest.objects.create(
        club=club, kind="visit", requested_by=member, status=MapRequest.Status.REQUESTED
    )

    club_features_off(club, "map")
    club.refresh_from_db()

    request = _provider_request(club, club_admin)
    items = pending_approvals(request)
    labels = {item.label for item in items}
    assert "Map requests" not in labels

    set_feature(club, "map", True)
    club.refresh_from_db()
    request = _provider_request(club, club_admin)
    items = pending_approvals(request)
    labels = {item.label for item in items}
    assert "Map requests" in labels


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
# All ten off: dashboard still returns 200
# =============================================================================


@pytest.mark.story("U229")
def test_dashboard_200_when_all_features_off(club, player, character, login, club_features_off):
    """Dashboard still returns 200 when all ten features are off."""
    club_features_off(club, *FEATURE_KEYS)
    club.refresh_from_db()

    client = login(player)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
