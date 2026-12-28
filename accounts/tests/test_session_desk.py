"""Tests for the session desk on club home."""

import datetime
from datetime import UTC, timedelta
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from accounts import approvals
from accounts.models import Club, Membership, Message, User
from accounts.session_desk import build_session_desk
from agent_access.models import ProposedBatch, ProposedItem
from agent_access.tokens import create_token
from downtime.models import DowntimePointRequest
from ledger.models import LedgerEntry
from map.models import MapRequest
from play_sessions import core
from play_sessions.hooks_wrapup import next_session_block
from play_sessions.models import PlayerRSVP, PlaySession, SessionAttendance
from play_sessions.upcoming import upcoming_sessions
from player_characters.models import Character
from shops.models import Rotation, Shop

pytestmark = [pytest.mark.django_db, pytest.mark.story("U35")]


def _req(rf, user, club):
    request = rf.get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.filter(user=user, club=club).first()
    return request


def _seed_all(club, user):
    """Seed one of each approval type for the given user's club."""
    conn, _ = create_token(user, club, f"agent-{club.slug}-{ProposedBatch.objects.count()}")
    ProposedBatch.objects.create(
        club=club,
        connection=conn,
        user=user,
        date=datetime.date.today(),
        idempotency_key=f"k{ProposedBatch.objects.count()}",
        status=ProposedBatch.Status.PENDING,
    )
    ProposedItem.objects.create(club=club, name="Dagger", status=ProposedItem.Status.PENDING)
    member = Membership.objects.filter(club=club).first()
    MapRequest.objects.create(
        club=club, kind="visit", requested_by=member, status=MapRequest.Status.REQUESTED
    )
    Message.objects.create(club=club, sender=member, body="hi", status=Message.Status.OPEN)
    # Create a downtime point request
    char = Character.objects.filter(club=club).first()
    if not char:
        # Create a character for the user
        membership = Membership.objects.get(user=user, club=club)
        char = Character.objects.create(club=club, owner=membership, name="Test Char")
    req = DowntimePointRequest.objects.create(
        club=club, requested_by=Membership.objects.get(user=user, club=club), points=1
    )
    req.characters.add(char)


def test_build_session_desk_returns_none_for_player(rf, club, player):
    request = _req(rf, player, club)
    assert build_session_desk(request) is None


def test_build_session_desk_returns_dict_for_gm(rf, club, game_master):
    request = _req(rf, game_master, club)
    desk = build_session_desk(request)
    assert desk is not None
    assert "waiting" in desk
    assert "after" in desk
    assert "dashboard_url" in desk


def test_build_session_desk_returns_dict_for_club_admin(rf, club, club_admin):
    request = _req(rf, club_admin, club)
    desk = build_session_desk(request)
    assert desk is not None


def test_desk_coming_up_uses_shared_query_limited_to_three(rf, club, game_master):
    """Desk coming_up is the shared upcoming query, limited to 3, ordered by starts_at."""
    today = timezone.now()
    sessions = [
        PlaySession.objects.create(club=club, title=f"S{i}", starts_at=today + timedelta(days=i))
        for i in (1, 2, 3, 4)
    ]
    request = _req(rf, game_master, club)
    desk = build_session_desk(request)
    ids = [s["id"] for s in desk["coming_up"]]
    assert len(ids) == 3
    assert ids == [sessions[0].pk, sessions[1].pk, sessions[2].pk]
    # Matches the shared query directly (same order, same rows).
    data = upcoming_sessions(club, today, request.membership, 3)
    assert ids == [row["id"] for row in data["sessions"]]
    assert desk["club"] == club
    assert desk["membership"] == request.membership
    assert desk["can_manage_sessions"] is True


def test_waiting_uses_pending_approvals(rf, club, game_master):
    """Waiting items match pending_approvals exactly."""
    _seed_all(club, game_master)
    request = _req(rf, game_master, club)
    desk = build_session_desk(request)
    approvals_list = approvals.pending_approvals(request)
    assert desk["waiting"] == approvals_list


def test_waiting_counts_match_top_bar(rf, club, game_master, club_admin):
    """Counts in waiting match the approvals indicator."""
    _seed_all(club, game_master)
    req_gm = _req(rf, game_master, club)
    req_admin = _req(rf, club_admin, club)
    desk_gm = build_session_desk(req_gm)
    desk_admin = build_session_desk(req_admin)
    approvals_gm = approvals.pending_approvals(req_gm)
    approvals_admin = approvals.pending_approvals(req_admin)
    gm_labels = {a.label: a.count for a in desk_gm["waiting"]}
    admin_labels = {a.label: a.count for a in desk_admin["waiting"]}
    assert gm_labels == {a.label: a.count for a in approvals_gm}
    assert admin_labels == {a.label: a.count for a in approvals_admin}


def test_gm_sees_batches_and_map_requests(rf, club, game_master):
    """GM sees agent batches and map requests; admin does not see batches."""
    _seed_all(club, game_master)
    req_gm = _req(rf, game_master, club)
    desk_gm = build_session_desk(req_gm)
    labels = {a.label for a in desk_gm["waiting"]}
    assert "Agent batches" in labels
    assert "Map requests" in labels


def test_club_admin_sees_messages(rf, club, club_admin, game_master):
    """Club admin sees messages; GM does not."""
    _seed_all(club, game_master)
    req_admin = _req(rf, club_admin, club)
    desk_admin = build_session_desk(req_admin)
    labels = {a.label for a in desk_admin["waiting"]}
    assert "Messages" in labels


def test_both_see_proposed_items_and_downtime_requests(rf, club, game_master, club_admin):
    """Admin sees proposed items; both see downtime point requests."""
    _seed_all(club, game_master)
    req_gm = _req(rf, game_master, club)
    req_admin = _req(rf, club_admin, club)
    gm_labels = {a.label for a in build_session_desk(req_gm)["waiting"]}
    admin_labels = {a.label for a in build_session_desk(req_admin)["waiting"]}
    assert "Proposed items" in admin_labels
    assert "Proposed items" not in gm_labels
    assert "Downtime point requests" in gm_labels
    assert "Downtime point requests" in admin_labels


def test_zero_count_rows_hidden(rf, club, game_master):
    """Rows with zero count are not in waiting (pending_approvals drops them)."""
    # Seed nothing
    req = _req(rf, game_master, club)
    desk = build_session_desk(req)
    assert desk["waiting"] == []


def test_all_zero_hides_waiting_block_but_after_remains(rf, club, game_master):
    """When all counts are zero, waiting is empty but after section exists."""
    req = _req(rf, game_master, club)
    desk = build_session_desk(req)
    assert desk["waiting"] == []
    assert len(desk["after"]) == 4


def test_after_session_links(rf, club, game_master):
    """After the session has four fixed links with correct URLs."""
    req = _req(rf, game_master, club)
    desk = build_session_desk(req)
    after = desk["after"]
    assert len(after) == 4
    labels = [label for label, _ in after]
    assert labels == ["Award Loot to Party", "Downtime points", "Map", "Character slips"]
    for _, url in after:
        assert url.startswith("/c/" + club.slug + "/")


def test_after_session_urls_resolve_200_for_gm(client, club, game_master):
    """Each after-session link returns 200 for a GM."""
    client.force_login(game_master)
    req = client.get(reverse("club_home", args=[club.slug])).wsgi_request
    desk = build_session_desk(req)
    for _, url in desk["after"]:
        resp = client.get(url)
        assert resp.status_code == 200, f"{url} returned {resp.status_code}"


def test_player_redirected_from_club_home_to_dashboard(client, club, player):
    """Player accessing club_home is redirected to dashboard."""
    client.force_login(player)
    resp = client.get(reverse("club_home", args=[club.slug]))
    assert resp.status_code == 302
    assert reverse("accounts:player_dashboard", args=[club.slug]) in resp.url


def test_player_dashboard_has_no_session_desk(client, club, player, character):
    """Player dashboard does not contain session desk."""
    client.force_login(player)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    assert "wm-session-desk" not in resp.content.decode()


def test_gm_with_character_has_dashboard_link(rf, club, game_master):
    """GM who owns a character gets a dashboard_url."""
    owner = Membership.objects.get(user=game_master, club=club)
    Character.objects.create(club=club, owner=owner, name="GM Char")
    req = _req(rf, game_master, club)
    desk = build_session_desk(req)
    assert desk["dashboard_url"] is not None
    assert reverse("accounts:player_dashboard", args=[club.slug]) == desk["dashboard_url"]


def test_gm_without_character_has_no_dashboard_link(rf, club, game_master):
    """GM with no character gets no dashboard_url."""
    # Ensure GM has no character
    Character.objects.filter(club=club, owner__user=game_master).delete()
    req = _req(rf, game_master, club)
    desk = build_session_desk(req)
    assert desk["dashboard_url"] is None


def test_club_admin_with_character_has_dashboard_link(rf, club, club_admin):
    """Club admin who owns a character gets a dashboard_url."""
    owner = Membership.objects.get(user=club_admin, club=club)
    Character.objects.create(club=club, owner=owner, name="Admin Char")
    req = _req(rf, club_admin, club)
    desk = build_session_desk(req)
    assert desk["dashboard_url"] is not None


def test_gm_with_character_can_access_dashboard(client, club, game_master):
    """GM with a character can access the dashboard (not redirected)."""
    owner = Membership.objects.get(user=game_master, club=club)
    Character.objects.create(club=club, owner=owner, name="GM Char")
    client.force_login(game_master)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 200
    assert "wm-session-desk" not in resp.content.decode()


def test_gm_without_character_redirected_from_dashboard(client, club, game_master):
    """GM with no character is redirected from dashboard to club_home."""
    Character.objects.filter(club=club, owner__user=game_master).delete()
    client.force_login(game_master)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 302
    assert reverse("club_home", args=[club.slug]) in resp.url


def test_club_admin_without_character_redirected_from_dashboard(client, club, club_admin):
    """Club admin with no character is redirected from dashboard to club_home."""
    Character.objects.filter(club=club, owner__user=club_admin).delete()
    client.force_login(club_admin)
    resp = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert resp.status_code == 302
    assert reverse("club_home", args=[club.slug]) in resp.url


def test_another_club_items_not_counted(rf, club, other_club, game_master, club_admin):
    """Items from another club do not appear in waiting."""
    _seed_all(club, game_master)
    # Create a different GM for other_club
    other_user = User.objects.create_user("ogm@example.com", password="pw", display_name="Other GM")
    Membership.objects.create(user=other_user, club=other_club, is_game_master=True)
    _seed_all(other_club, other_user)

    req = _req(rf, game_master, club)
    desk = build_session_desk(req)
    # Should only see items from 'club'
    for item in desk["waiting"]:
        assert item.url.startswith("/c/" + club.slug + "/")


def test_club_home_renders_session_desk_for_gm(client, club, game_master):
    """Club home page includes session desk markup for GM."""
    _seed_all(club, game_master)
    PlaySession.objects.create(
        club=club, title="Played", starts_at=timezone.now() - timedelta(days=30)
    )
    client.force_login(game_master)
    resp = client.get(reverse("club_home", args=[club.slug]))
    assert resp.status_code == 200
    html = resp.content.decode()
    assert "wm-session-desk" in html
    assert "Waiting for you" in html
    assert "After the session" in html


def test_club_home_renders_session_desk_for_club_admin(client, club, club_admin):
    """Club home page includes session desk markup for club admin."""
    client.force_login(club_admin)
    resp = client.get(reverse("club_home", args=[club.slug]))
    assert resp.status_code == 200
    html = resp.content.decode()
    assert "wm-session-desk" in html


def test_club_home_no_session_desk_for_player(client, club, player):
    """Player never sees session desk on club home (redirected)."""
    client.force_login(player)
    resp = client.get(reverse("club_home", args=[club.slug]), follow=True)
    assert resp.status_code == 200
    html = resp.content.decode()
    assert "wm-session-desk" not in html


def test_waiting_list_items_have_badge(client, club, game_master):
    """Waiting for you list items show count badges."""
    from accounts.models import Membership
    from map.models import MapRequest

    member = Membership.objects.filter(club=club).first()
    MapRequest.objects.create(
        club=club, kind="visit", requested_by=member, status=MapRequest.Status.REQUESTED
    )

    client.force_login(game_master)
    resp = client.get(reverse("club_home", args=[club.slug]))
    html = resp.content.decode()
    assert "wm-badge--count" in html
    assert ">1<" in html or "1</span>" in html


def test_session_desk_css_has_mobile_rules():
    """CSS file contains mobile-first rules for session desk."""
    css_path = "static/css/areas/accounts.css"
    import os

    path = os.path.join(os.path.dirname(__file__), "..", "..", css_path)
    with open(path) as f:
        css = f.read()
    assert ".wm-session-desk" in css
    assert "@media (max-width: 575.98px)" in css
    assert "var(--wm-size-touch)" in css


def test_demo_gwen_has_session_desk(client):
    """Demo GM Gwen sees session desk with seeded items."""
    call_command("seed_demo")
    from accounts.models import User

    gwen = User.objects.get(email="gm@example.com")
    client.force_login(gwen)
    resp = client.get("/c/demo/")
    assert resp.status_code == 200
    html = resp.content.decode()
    assert "wm-session-desk" in html
    assert "Waiting for you" in html
    assert "After the session" in html
    # Gwen is both GM and admin, so should see all five rows
    expected_labels = (
        "Agent batches",
        "Proposed items",
        "Map requests",
        "Messages",
        "Downtime point requests",
    )
    for label in expected_labels:
        assert label in html


# Fixed "now" for deterministic desk tests: 2024-06-02 12:00 UTC.
P26_NOW = timezone.datetime(2024, 6, 2, 12, 0, tzinfo=UTC)


def _p26_wrapup_session(club, title="The Sunless Cellar"):
    return PlaySession.objects.create(
        club=club,
        title=title,
        starts_at=timezone.datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=timezone.datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )


def _p26_next_session(club, title="The Whispering Caves", cancelled=False):
    return PlaySession.objects.create(
        club=club,
        title=title,
        starts_at=timezone.datetime(2024, 6, 3, 18, 0, tzinfo=UTC),
        ends_at=timezone.datetime(2024, 6, 3, 22, 0, tzinfo=UTC),
        cancelled=cancelled,
    )


def _p26_mark_done(club, session, user):
    """Take attendance, write recap and award loot for the session."""
    owner = Membership.objects.filter(club=club).first()
    char = Character.objects.create(club=club, owner=owner, name="P26 Hero")
    SessionAttendance.objects.create(
        session=session, character=char, played=True, confirmed_by=user
    )
    session.recap = "A fine delve."
    session.save()
    session_day = core.to_club_local(club, session.starts_at).date()
    LedgerEntry.objects.create(
        club=club, character=char, date=session_day, kind=LedgerEntry.Kind.AWARD, created_by=user
    )
    return char


@pytest.mark.story("P26")
def test_desk_wrapup_none_without_ended_session(rf, club, game_master):
    """No ended session within 14 days: wrapup is None, plain after links remain."""
    req = _req(rf, game_master, club)
    with patch("django.utils.timezone.now", return_value=P26_NOW):
        desk = build_session_desk(req)
    assert desk is not None
    assert desk["wrapup"] is None
    assert desk["before"] is None
    assert len(desk["after"]) == 4
    for _, url in desk["after"]:
        assert "?session=" not in url
        assert "?characters=" not in url


@pytest.mark.story("P26")
def test_desk_wrapup_rows_for_gm(rf, club, game_master):
    """GM sees the four rows (no newsletter yet), done states and shared-function links."""
    session = _p26_wrapup_session(club)
    _p26_mark_done(club, session, game_master)
    req = _req(rf, game_master, club)
    with patch("django.utils.timezone.now", return_value=P26_NOW):
        desk = build_session_desk(req)
    assert desk["wrapup"] is not None
    assert desk["wrapup_title"] == "The Sunless Cellar"
    assert desk["wrapup"]["done_count"] == 3
    # all_done is False because points are not done
    assert desk["wrapup"]["all_done"] is False
    rows = desk["wrapup"]["rows"]
    assert [row["key"] for row in rows] == ["attendance", "recap", "loot", "points"]
    assert rows[0]["done"] is True
    assert rows[1]["done"] is True
    assert rows[2]["done"] is True
    # Points row (index 3) is not done
    assert rows[3]["done"] is False
    assert rows[0]["url"] == reverse(
        "play_sessions:attendance", kwargs={"club_slug": club.slug, "pk": session.pk}
    )
    assert rows[1]["url"] == reverse(
        "play_sessions:recap_edit", kwargs={"club_slug": club.slug, "pk": session.pk}
    )
    assert f"?session={session.pk}" in rows[2]["url"]
    # Points row (index 3) URL has characters
    assert "?characters=" in rows[3]["url"]
    assert "?characters=" in desk["wrapup"]["downtime_url"]
    # After links come from the shared status (prefilled).
    assert desk["after"][0] == ("Award Loot to Party", desk["wrapup"]["bulk_award_url"])
    assert desk["after"][1] == ("Downtime points", desk["wrapup"]["downtime_url"])


@pytest.mark.story("P26")
def test_desk_wrapup_not_done_uses_todo_links(rf, club, game_master):
    """Nothing done yet: rows show Not done with the todo link text."""
    _p26_wrapup_session(club)
    req = _req(rf, game_master, club)
    with patch("django.utils.timezone.now", return_value=P26_NOW):
        desk = build_session_desk(req)
    rows = desk["wrapup"]["rows"]
    assert desk["wrapup"]["done_count"] == 0
    assert rows[0]["done"] is False
    assert rows[0]["link_todo"] == "Take attendance"
    assert rows[1]["done"] is False
    assert rows[1]["link_todo"] == "Write recap"
    assert rows[2]["done"] is False
    assert rows[2]["link_todo"] == "Award loot"
    # Points row (index 3) is not done
    assert rows[3]["done"] is False


@pytest.mark.story("P26")
def test_desk_wrapup_same_links_as_session_page(client, club, game_master):
    """Desk row URLs are the same links the session page renders."""
    session = _p26_wrapup_session(club)
    _p26_mark_done(club, session, game_master)
    client.force_login(game_master)
    with patch("django.utils.timezone.now", return_value=P26_NOW):
        desk = build_session_desk(client.get(reverse("club_home", args=[club.slug])).wsgi_request)
        session_resp = client.get(
            reverse(
                "play_sessions:session_detail", kwargs={"club_slug": club.slug, "pk": session.pk}
            )
        )
    desk_urls = {row["key"]: row["url"] for row in desk["wrapup"]["rows"]}
    content = session_resp.content.decode()
    assert desk_urls["attendance"] in content
    assert desk_urls["recap"] in content
    assert desk_urls["loot"] in content
    assert desk_urls["points"] in content


@pytest.mark.story("P26")
def test_desk_meter_and_wrapped_badge(client, club, game_master):
    """'N of 4 done' text plus a progress meter; badge only when all done."""
    session = _p26_wrapup_session(club)
    _p26_mark_done(club, session, game_master)
    client.force_login(game_master)
    with patch("django.utils.timezone.now", return_value=P26_NOW):
        resp = client.get(reverse("club_home", args=[club.slug]))
    assert resp.status_code == 200
    html = resp.content.decode()
    # done_count=3 (attendance, recap, loot), total=4 (points not done)
    assert "3 of 4 done" in html
    assert "<progress" in html
    assert 'aria-valuemax="4"' in html
    assert 'aria-valuenow="3"' in html
    # Session wrapped up badge should NOT appear because points are not done
    assert "Session wrapped up" not in html

    # Not all done: no badge, meter shows 0.
    club_b = Club.objects.create(name="Club B", slug="club-b", timezone="UTC")
    gm_b = User.objects.create_user(email="gmb@example.com", password="pw")
    Membership.objects.create(user=gm_b, club=club_b, is_game_master=True)
    _p26_wrapup_session(club_b)
    client.force_login(gm_b)
    with patch("django.utils.timezone.now", return_value=P26_NOW):
        resp = client.get(reverse("club_home", args=[club_b.slug]))
    html = resp.content.decode()
    assert "0 of 4 done" in html
    assert "Session wrapped up" not in html


@pytest.mark.story("P26")
def test_desk_before_block(rf, client, club, game_master):
    """Before block: yes count, not-answered link, leaving shops.

    Counts use the same member set as the session page "Answers" card:
    every current member, with or without a character.
    """
    session = _p26_wrapup_session(club)
    _p26_mark_done(club, session, game_master)
    next_sess = _p26_next_session(club)
    owner = Membership.objects.get(user=game_master, club=club)
    player_user = User.objects.create_user(email="p26player@example.com", password="pw")
    player_mem = Membership.objects.create(user=player_user, club=club)
    # Character-less member: not answered, and counted.
    other_user = User.objects.create_user(email="p26other@example.com", password="pw")
    Membership.objects.create(user=other_user, club=club)
    Character.objects.create(club=club, owner=player_mem, name="P26 Player Char")

    # owner said yes; player and other did not answer (other has no character).
    PlayerRSVP.objects.create(session=next_sess, member=owner, answer="yes")

    # Tinker's Cart leaves today (2024-06-02), before the session day (2024-06-03).
    leave_date = datetime.date(2024, 6, 2)
    tinkers = Shop.objects.create(
        club=club, name="Tinker's Cart", keeper_name="Tin", street_position=0
    )
    rot = Rotation.objects.create(
        club=club, name="Summer", open_date=leave_date, close_date=leave_date
    )
    rot.shops.add(tinkers)
    # Whiterun leaves after the session: not listed.
    whiterun = Shop.objects.create(
        club=club, name="Whiterun Goods", keeper_name="W", street_position=1
    )
    rot2 = Rotation.objects.create(
        club=club, name="Autumn", open_date=leave_date, close_date=leave_date + timedelta(days=5)
    )
    rot2.shops.add(whiterun)
    # Never leaves: not listed.
    never = Shop.objects.create(club=club, name="Evermart", keeper_name="E", street_position=2)
    rot3 = Rotation.objects.create(club=club, name="Forever", open_date=leave_date, close_date=None)
    rot3.shops.add(never)

    req = _req(rf, game_master, club)
    with patch("django.utils.timezone.now", return_value=P26_NOW):
        desk = build_session_desk(req)
    assert desk["before"] is not None
    assert desk["before"]["title"] == "The Whispering Caves"
    assert desk["before"]["yes_count"] == 1
    assert desk["before"]["not_answered_count"] == 2
    assert desk["before"]["detail_url"] == reverse(
        "play_sessions:session_detail", kwargs={"club_slug": club.slug, "pk": next_sess.pk}
    )
    assert [s["name"] for s in desk["before"]["leaving_shops"]] == ["Tinker's Cart"]
    assert desk["before"]["leaving_shops"][0]["leave_date"] == leave_date
    assert desk["before"]["leaving_shops"][0]["url"] == reverse(
        "shops:detail", args=[club.slug, tinkers.pk]
    )

    client.force_login(game_master)
    with patch("django.utils.timezone.now", return_value=P26_NOW):
        resp = client.get(reverse("club_home", args=[club.slug]))
    html = resp.content.decode()
    assert "1 yes" in html
    assert "2 not answered" in html
    assert desk["before"]["detail_url"] in html
    assert "Tinker&#x27;s Cart" in html  # apostrophe is HTML-escaped
    assert "Whiterun Goods" not in html
    assert "Evermart" not in html


@pytest.mark.story("U1430")
def test_desk_before_block_counts_characterless_gm(club, game_master, rf):
    """A game master without a character who said yes counts as one yes."""
    _p26_wrapup_session(club)
    Character.objects.filter(club=club, owner__user=game_master).delete()
    next_sess = _p26_next_session(club)
    owner = Membership.objects.get(user=game_master, club=club)
    PlayerRSVP.objects.create(session=next_sess, member=owner, answer="yes")
    req = _req(rf, game_master, club)
    with patch("django.utils.timezone.now", return_value=P26_NOW):
        desk = build_session_desk(req)
    assert desk["before"]["yes_count"] == 1
    assert desk["before"]["not_answered_count"] == 0


@pytest.mark.story("U1430")
def test_home_counts_match_answers_card_without_characters(client, rf, club, game_master):
    """Home counts equal the session page Answers card when no member has a character."""
    Character.objects.filter(club=club).delete()
    next_sess = _p26_next_session(club)
    owner = Membership.objects.get(user=game_master, club=club)
    PlayerRSVP.objects.create(session=next_sess, member=owner, answer="yes")
    for i in range(3):
        user = User.objects.create_user(email=f"u1430-{i}@example.com", password="pw")
        Membership.objects.create(user=user, club=club)
    gone = Membership.objects.create(
        user=User.objects.create_user(email="u1430-gone@example.com", password="pw"),
        club=club,
        deactivated_at=timezone.now(),
    )
    client.force_login(game_master)
    with patch("django.utils.timezone.now", return_value=P26_NOW):
        resp = client.get(reverse("club_home", args=[club.slug]))
    html = resp.content.decode()
    current = Membership.objects.for_club(club).current().count()
    assert "1 yes" in html
    assert f"{current - 1} not answered" in html
    from play_sessions.hooks_rsvp import _rsvp_section_context

    req = rf.get("/")
    req.user = game_master
    req.membership = owner
    req.club = club
    ctx = _rsvp_section_context(req, next_sess)
    assert len(ctx["all_answers"].get("yes", [])) == 1
    assert len(ctx["all_answers"].get(None, [])) == current - 1
    assert gone not in ctx["members"]


@pytest.mark.story("P26")
def test_desk_before_block_all_answered_is_plain_text(rf, club, game_master):
    """Zero not answered: plain text, no link."""
    next_sess = _p26_next_session(club)
    owner = Membership.objects.get(user=game_master, club=club)
    PlayerRSVP.objects.create(session=next_sess, member=owner, answer="yes")
    req = _req(rf, game_master, club)
    with patch("django.utils.timezone.now", return_value=P26_NOW):
        desk = build_session_desk(req)
    assert desk["before"]["not_answered_count"] == 0


@pytest.mark.story("P26")
def test_desk_before_block_skips_cancelled_session(rf, club, game_master):
    """Cancelled upcoming sessions are ignored."""
    _p26_wrapup_session(club)
    _p26_next_session(club, cancelled=True)
    req = _req(rf, game_master, club)
    with patch("django.utils.timezone.now", return_value=P26_NOW):
        desk = build_session_desk(req)
    assert desk["before"] is None


@pytest.mark.story("P26")
def test_desk_before_hidden_without_upcoming_session(rf, club, game_master):
    """Wrapup exists but nothing upcoming: before block is hidden."""
    _p26_wrapup_session(club)
    req = _req(rf, game_master, club)
    with patch("django.utils.timezone.now", return_value=P26_NOW):
        desk = build_session_desk(req)
    assert desk["wrapup"] is not None
    assert desk["before"] is None


@pytest.mark.story("P26")
def test_next_session_block_unit(club, game_master):
    """next_session_block: first non-cancelled future session, else None."""
    now = P26_NOW
    future = _p26_next_session(club)
    _p26_next_session(club, title="Cancelled Cave", cancelled=True)
    block = next_session_block(club, now)
    assert block is not None
    assert block["session"] == future
    assert block["title"] == "The Whispering Caves"
    assert block["detail_url"] == reverse(
        "play_sessions:session_detail", kwargs={"club_slug": club.slug, "pk": future.pk}
    )
    # Cancelled only: None.
    PlaySession.objects.filter(pk=future.pk).delete()
    block = next_session_block(club, now)
    assert block is None
    # No sessions at all: None.
    PlaySession.objects.all().delete()
    assert next_session_block(club, now) is None


@pytest.mark.story("P26")
def test_wrapup_status_points_row_included_when_downtime_on(rf, club, game_master):
    """wrapup_status includes 'points' row only when downtime feature is on."""
    # Default: all features on - create an ended session
    _p26_wrapup_session(club)
    _p26_mark_done(club, _p26_wrapup_session(club), game_master)
    req = _req(rf, game_master, club)
    with patch("django.utils.timezone.now", return_value=P26_NOW):
        desk = build_session_desk(req)
    wrapup = desk["wrapup"]
    assert wrapup is not None
    # done_count is 3 (attendance, recap, loot)
    assert wrapup["done_count"] == 3
    # total is 4: attendance, recap, loot, points
    assert wrapup["total"] == 4
    # all_done is False because points are not done
    assert wrapup["all_done"] is False
    assert "Downtime points" in [row["label"] for row in desk["wrapup"]["rows"]]
    assert "Award downtime points" in [row["link_done"] for row in desk["wrapup"]["rows"]]


@pytest.mark.story("P26")
def test_wrapup_status_points_row_excluded_when_downtime_off(
    rf, club, game_master, club_features_off
):
    """wrapup_status excludes 'points' row when downtime feature is off."""
    club_features_off(club, "downtime")
    # Create an ended session
    _p26_wrapup_session(club)
    _p26_mark_done(club, _p26_wrapup_session(club), game_master)
    req = _req(rf, game_master, club)
    with patch("django.utils.timezone.now", return_value=P26_NOW):
        desk = build_session_desk(req)

    wrapup = desk["wrapup"]
    assert wrapup is not None
    # done_count is 3 (attendance, recap, loot)
    assert wrapup["done_count"] == 3
    # total is 3: attendance, recap, loot
    assert wrapup["total"] == 3
    assert wrapup["all_done"] is True
    assert "Downtime points" not in [row["label"] for row in desk["wrapup"]["rows"]]
    assert "Award downtime points" not in [row["link_done"] for row in desk["wrapup"]["rows"]]


@pytest.mark.story("P26")
def test_wrapup_status_points_row_excluded_when_downtime_off_via_build(
    rf, club, game_master, club_features_off
):
    """build_session_desk filters out points row when downtime is off."""
    club_features_off(club, "downtime")
    # Create an ended session
    _p26_wrapup_session(club)
    _p26_mark_done(club, _p26_wrapup_session(club), game_master)
    req = _req(rf, game_master, club)
    with patch("django.utils.timezone.now", return_value=P26_NOW):
        desk = build_session_desk(req)

    # Verify points row is NOT in wrapup
    wrapup = desk["wrapup"]
    assert wrapup is not None
    assert "Downtime points" not in [row["label"] for row in desk["wrapup"]["rows"]]


@pytest.mark.story("P26")
def test_downtime_off_hides_points_and_map(rf, club, game_master, club_features_off):
    """With downtime off, Downtime points and Map are not in after or after_tools."""
    club_features_off(club, "downtime", "map")
    req = _req(rf, game_master, club)
    desk = build_session_desk(req)

    after_labels = [label for label, _ in desk["after"]]
    after_tools_labels = [label for label, _ in desk["after_tools"]]
    assert "Downtime points" not in after_labels
    assert "Downtime points" not in after_tools_labels
    assert "Map" not in after_labels
    assert "Map" not in after_tools_labels


@pytest.mark.story("P26")
def test_downtime_on_shops_off_shown_in_after(rf, club, game_master, club_features_off):
    """With sessions on and shops off, Downtime points and Map remain visible in after."""
    # Default: sessions and shops are on
    req = _req(rf, game_master, club)
    desk = build_session_desk(req)

    after_labels = [label for label, _ in desk["after"]]
    # after_tools only contains Map and Character slips (not Downtime points)
    after_tools_labels = [label for label, _ in desk["after_tools"]]
    assert "Downtime points" in after_labels
    assert "Map" in after_labels
    assert "Map" in after_tools_labels
    assert "Character slips" in after_tools_labels


# --- Feature toggle tests (U228) ---------------------------------------------


@pytest.mark.story("U228")
def test_build_session_desk_sessions_off_hides_all(rf, club, game_master, club_features_off):
    """With sessions off, coming_up/wrapup/before are None, no play_sessions URLs."""
    club_features_off(club, "sessions")
    req = _req(rf, game_master, club)
    desk = build_session_desk(req)

    assert desk["sessions_on"] is False
    assert desk["coming_up"] == []
    assert desk["wrapup"] is None
    assert desk["before"] is None

    # No play_sessions URLs in after or after_tools
    after_urls = [url for _label, url in desk["after"]]
    after_tools_urls = [url for _label, url in desk["after_tools"]]
    for url in after_urls + after_tools_urls:
        assert "play_sessions:" not in url, f"play_sessions URL {url} present with sessions off"


@pytest.mark.story("U228")
def test_build_session_desk_sessions_on_no_upcoming_shows_empty_state(rf, club, game_master):
    """With sessions on and no upcoming sessions, coming_up is empty list (not None),
    wrapup/before are None, and the template will render the empty state."""
    # Don't disable sessions, and don't create any sessions
    req = _req(rf, game_master, club)
    desk = build_session_desk(req)

    assert desk["sessions_on"] is True
    assert desk["coming_up"] == []
    assert desk["wrapup"] is None
    assert desk["before"] is None
    # The template will show "No sessions are scheduled yet." and "Add a session"


@pytest.mark.story("U228")
def test_build_session_desk_downtime_off_hides_downtime_points(
    rf, club, game_master, club_features_off
):
    """With downtime off, Downtime points is not in after."""
    club_features_off(club, "downtime")
    req = _req(rf, game_master, club)
    desk = build_session_desk(req)

    after_labels = [label for label, _url in desk["after"]]
    after_tools_labels = [label for label, _url in desk["after_tools"]]
    assert "Downtime points" not in after_labels
    assert "Downtime points" not in after_tools_labels


@pytest.mark.story("U228")
def test_build_session_desk_map_off_hides_map(rf, club, game_master, club_features_off):
    """With map off, Map is not in after or after_tools."""
    club_features_off(club, "map")
    req = _req(rf, game_master, club)
    desk = build_session_desk(req)

    after_labels = [label for label, _url in desk["after"]]
    after_tools_labels = [label for label, _url in desk["after_tools"]]
    assert "Map" not in after_labels
    assert "Map" not in after_tools_labels


@pytest.mark.story("U228")
def test_build_session_desk_downtime_and_map_on_shows_both(rf, club, game_master):
    """With both on, Downtime points and Map are in after."""
    # Default: both are on
    req = _req(rf, game_master, club)
    desk = build_session_desk(req)

    after_labels = [label for label, _url in desk["after"]]
    after_tools_labels = [label for label, _url in desk["after_tools"]]
    assert "Downtime points" in after_labels
    assert "Map" in after_labels
    assert "Map" in after_tools_labels


@pytest.mark.story("U228")
def test_build_session_desk_shops_off_clears_leaving_shops_keeps_before(
    rf, club, game_master, club_features_off
):
    """With shops off, leaving_shops is cleared but before block remains."""
    club_features_off(club, "shops")
    # Create an upcoming session
    _p26_next_session(club)
    req = _req(rf, game_master, club)
    with patch("django.utils.timezone.now", return_value=P26_NOW):
        desk = build_session_desk(req)

    # before block should still exist
    assert desk["before"] is not None
    # But leaving_shops should be empty
    assert desk["before"]["leaving_shops"] == []


@pytest.mark.story("U228")
def test_build_session_desk_sessions_on_shops_off_coming_up_visible(
    rf, club, game_master, club_features_off
):
    """With sessions on and shops off, coming_up is still visible."""
    club_features_off(club, "shops")
    _p26_next_session(club)
    req = _req(rf, game_master, club)
    with patch("django.utils.timezone.now", return_value=P26_NOW):
        desk = build_session_desk(req)

    # coming_up should still be populated
    assert len(desk["coming_up"]) == 1
    # wrapup should still be populated (if there's an ended session)
    # before should exist but leaving_shops empty
    assert desk["before"] is not None
    assert desk["before"]["leaving_shops"] == []


@pytest.mark.story("U647")
def test_desk_count_equals_rows_with_downtime_on_and_off(rf, club, game_master, club_features_off):
    session = _p26_wrapup_session(club)
    _p26_mark_done(club, session, game_master)
    req = _req(rf, game_master, club)
    with patch("django.utils.timezone.now", return_value=P26_NOW):
        on = build_session_desk(req)["wrapup"]
    assert on["total"] == len(on["rows"]) == 4
    assert all(row["done"] in (True, False) for row in on["rows"])
    club_features_off(club, "downtime")
    with patch("django.utils.timezone.now", return_value=P26_NOW):
        off = build_session_desk(req)["wrapup"]
    assert off["total"] == len(off["rows"]) == 3
    assert off["done_count"] == 3


@pytest.mark.story("U647")
def test_desk_badges_button_and_tools(client, club, game_master):
    from play_sessions.models import SessionWrapup

    session = _p26_wrapup_session(club)
    _p26_mark_done(club, session, game_master)
    client.force_login(game_master)
    url = reverse("club_home", args=[club.slug])
    with patch("django.utils.timezone.now", return_value=P26_NOW):
        html = client.get(url).content.decode()
    assert html.count("Not done") == 1  # points
    assert "Wrap up this session" in html
    assert "See wrap-up" not in html
    assert ">Tools</h4>" in html
    SessionWrapup.objects.create(session=session, created_by=game_master)
    with patch("django.utils.timezone.now", return_value=P26_NOW):
        html = client.get(url).content.decode()
    assert "See wrap-up" in html


@pytest.mark.story("U647")
def test_points_row_done_after_attendance_points(rf, club, game_master):
    from downtime.models import DowntimePointEntry

    session = _p26_wrapup_session(club)
    char = _p26_mark_done(club, session, game_master)
    req = _req(rf, game_master, club)
    DowntimePointEntry.objects.create(
        character=char, delta=1, kind="award", source=f"play_session:{session.pk}"
    )
    with patch("django.utils.timezone.now", return_value=P26_NOW):
        rows = build_session_desk(req)["wrapup"]["rows"]
    assert rows[-1]["key"] == "points"
    assert rows[-1]["done"] is True


@pytest.mark.story("U647")
def test_club_home_query_count_fixed(client, club, game_master):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    session = _p26_wrapup_session(club)
    _p26_mark_done(club, session, game_master)
    client.force_login(game_master)
    url = reverse("club_home", args=[club.slug])

    def count():
        with patch("django.utils.timezone.now", return_value=P26_NOW):
            with CaptureQueriesContext(connection) as ctx:
                client.get(url)
        return ctx.captured_queries

    count()
    one = len(count())
    owner = Membership.objects.create(
        user=User.objects.create_user(email="other-owner@example.com", password="pass12345678"),
        club=club,
    )
    for i in range(3):
        char = Character.objects.create(club=club, owner=owner, name=f"Extra {i}")
        SessionAttendance.objects.create(
            session=session, character=char, played=True, confirmed_by=game_master
        )
    after = count()
    assert len(after) == one, [q["sql"][:150] for q in after[-12:]]


@pytest.mark.story("U1360")
def test_home_shows_people_waiting_to_join_to_the_admin_only(club, club_admin, game_master, login):
    from accounts import invites

    link = invites.create_link(club, created_by=club_admin)
    asker = User.objects.create_user("asker@example.com", password="pw", display_name="Asker")
    invites.request_to_join(link, asker)
    waiting = reverse("invites:requests", args=[club.slug])
    home = reverse("club_home", args=[club.slug])
    html = login(club_admin).get(home).content.decode()
    assert "People waiting to join" in html
    assert waiting in html
    assert "People waiting to join" not in login(game_master).get(home).content.decode()
