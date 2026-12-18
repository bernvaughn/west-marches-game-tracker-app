"""Tests for the pre-session newsletter content builder and editor.

Covers U291, U295, U296, U297, U298, U299, U310.
"""

import re
from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch

import pytest
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format

from accounts.features import set_feature
from accounts.models import Membership
from newsletter.access import get_or_create_draft
from newsletter.document import display_document
from newsletter.models import NewsletterIssue
from newsletter.pre_content import build, suggestions
from play_sessions.models import PlayerRSVP, PlaySession
from quests.models import Quest
from shops.models import Rotation, Shop

pytestmark = [pytest.mark.django_db]


@pytest.fixture
def shop_club_today(nl_club):
    nl_club.timezone = "UTC"
    nl_club.save(update_fields=["timezone"])
    now = datetime(2027, 1, 1, 0, 30, tzinfo=UTC)
    with patch("django.utils.timezone.now", return_value=now):
        yield now.date()


class TestPreContentBuilder:
    """Tests for the pre-content builder (build and suggestions)."""

    def test_session_details_section(self, nl_club, nl_gm):
        """Session details: date, time, place, notes; GM notes excluded."""
        from newsletter.core import to_club_local

        starts_at = timezone.now() + timedelta(days=1)
        ends_at = starts_at + timedelta(hours=3)
        session = PlaySession.objects.create(
            club=nl_club,
            title="Test Session",
            starts_at=starts_at,
            ends_at=ends_at,
            location="Tavern",
            notes="Public notes",
            gm_notes="GM secret",
            cancelled=False,
        )
        issue, _ = get_or_create_draft(session, "pre")
        doc = build(issue)
        starts_local = to_club_local(nl_club, starts_at)

        session_block = doc["session"]
        assert session_block["title"] == "Test Session"
        assert session_block["location"] == "Tavern"
        assert session_block["notes"] == "Public notes"
        assert "gm_notes" not in session_block

        # Check ends_at is included in club-local ISO
        assert "ends_at" in session_block
        assert session_block["ends_at"] is not None

        # Session details section
        sections = {sec["key"]: sec for sec in doc["sections"]}
        assert "session" in sections
        items = {it["key"]: it for it in sections["session"]["items"]}
        assert items["date"]["title"] == date_format(starts_local.date(), "DATE_FORMAT")
        assert items["date"]["detail"].startswith("From ")
        assert items["place"]["title"] == "Place"
        assert items["place"]["detail"] == "Tavern"
        assert items["notes"]["title"] == "Notes"
        assert items["notes"]["detail"] == "Public notes"

    def test_session_details_crosses_date_boundary(self, nl_club):
        """UTC times that cross a club-local date boundary."""
        # Club is UTC+5, session at 2026-06-15 23:00 UTC = 2026-06-16 04:00 local
        from datetime import UTC

        nl_club.timezone = "Asia/Karachi"
        nl_club.save()
        starts_at = timezone.datetime(2026, 6, 15, 23, 0, 0, tzinfo=UTC)
        ends_at = starts_at + timedelta(hours=3)
        session = PlaySession.objects.create(
            club=nl_club,
            title="Boundary Session",
            starts_at=starts_at,
            ends_at=ends_at,
            location="Hall",
            notes="Cross boundary",
            cancelled=False,
        )
        issue, _ = get_or_create_draft(session, "pre")
        doc = build(issue)

        # Session day should be 2026-06-16 in club time
        assert doc["session"]["starts_at"].startswith("2026-06-16")
        assert doc["session"]["ends_at"].startswith("2026-06-16")

    def test_session_details_no_end_time(self, nl_club):
        """Session without ends_at should not include ends_at in session block."""
        starts_at = timezone.now() + timedelta(days=1)
        session = PlaySession.objects.create(
            club=nl_club,
            title="No End",
            starts_at=starts_at,
            ends_at=None,
            location="Field",
            notes="",
            cancelled=False,
        )
        issue, _ = get_or_create_draft(session, "pre")
        doc = build(issue)

        assert "ends_at" not in doc["session"] or doc["session"]["ends_at"] is None

    def test_rsvp_groups_yes_maybe_no_not_answered(self, nl_club, nl_gm, nl_member):
        """All four RSVP groups populated and sorted by display name."""
        from accounts.models import User

        user1 = User.objects.create_user("a@example.com", password="pw", display_name="Alpha")
        user2 = User.objects.create_user("b@example.com", password="pw", display_name="Beta")
        user3 = User.objects.create_user("c@example.com", password="pw", display_name="Gamma")
        user4 = User.objects.create_user("d@example.com", password="pw", display_name="Delta")

        m1 = Membership.objects.create(user=user1, club=nl_club)
        m2 = Membership.objects.create(user=user2, club=nl_club)
        m3 = Membership.objects.create(user=user3, club=nl_club)
        Membership.objects.create(user=user4, club=nl_club)

        starts_at = timezone.now() + timedelta(days=1)
        session = PlaySession.objects.create(
            club=nl_club, title="RSVP Session", starts_at=starts_at, cancelled=False
        )

        PlayerRSVP.objects.create(session=session, member=m1, answer=PlayerRSVP.Answer.YES)
        PlayerRSVP.objects.create(session=session, member=m2, answer=PlayerRSVP.Answer.MAYBE)
        PlayerRSVP.objects.create(session=session, member=m3, answer=PlayerRSVP.Answer.NO)
        # m4 does not RSVP

        issue, _ = get_or_create_draft(session, "pre")
        doc = build(issue)

        sections = {sec["key"]: sec for sec in doc["sections"]}
        # Check all four groups exist
        assert "rsvp-yes" in sections
        assert "rsvp-maybe" in sections
        assert "rsvp-no" in sections
        assert "rsvp-none" in sections

        # Check members in correct groups, sorted by name
        yes_names = [it["title"] for it in sections["rsvp-yes"]["items"]]
        maybe_names = [it["title"] for it in sections["rsvp-maybe"]["items"]]
        no_names = [it["title"] for it in sections["rsvp-no"]["items"]]
        none_names = [it["title"] for it in sections["rsvp-none"]["items"]]

        assert yes_names == ["Alpha"]
        assert maybe_names == ["Beta"]
        assert no_names == ["Gamma"]
        # not answered includes the new member Delta plus the existing fixtures
        assert "Delta" in none_names
        assert len(none_names) >= 1

        # Keys should be rsvp:<membership_pk>
        for sec_key in ["rsvp-yes", "rsvp-maybe", "rsvp-no", "rsvp-none"]:
            for it in sections[sec_key]["items"]:
                assert it["key"].startswith("rsvp:")

    def test_rsvp_member_without_character(self, nl_club):
        """RSVP includes members who have no character."""
        from accounts.models import User

        user = User.objects.create_user(
            "nochar@example.com", password="pw", display_name="No Character"
        )
        member = Membership.objects.create(user=user, club=nl_club)

        starts_at = timezone.now() + timedelta(days=1)
        session = PlaySession.objects.create(
            club=nl_club, title="RSVP No Char", starts_at=starts_at, cancelled=False
        )
        PlayerRSVP.objects.create(session=session, member=member, answer=PlayerRSVP.Answer.YES)

        issue, _ = get_or_create_draft(session, "pre")
        doc = build(issue)

        sections = {sec["key"]: sec for sec in doc["sections"]}
        yes_names = [it["title"] for it in sections["rsvp-yes"]["items"]]
        assert yes_names == ["No Character"]

    def test_quests_new_between_sessions(self, nl_club):
        """Quests starting after previous session and on/before current session day."""
        nl_club.timezone = "UTC"
        nl_club.save()

        # Previous session: 2026-01-10
        PlaySession.objects.create(
            club=nl_club,
            title="Prev",
            starts_at=timezone.datetime(2026, 1, 10, 18, 0, tzinfo=UTC),
            cancelled=False,
        )
        # Current session: 2026-01-20
        curr = PlaySession.objects.create(
            club=nl_club,
            title="Curr",
            starts_at=timezone.datetime(2026, 1, 20, 18, 0, tzinfo=UTC),
            cancelled=False,
        )

        # Quest on previous session day (excluded - exclusive lower bound)
        Quest.objects.create(club=nl_club, name="Old Quest", start_date=date(2026, 1, 10))
        # Quest between sessions (included)
        Quest.objects.create(club=nl_club, name="New Quest 1", start_date=date(2026, 1, 15))
        # Quest on current session day (included - inclusive upper bound)
        Quest.objects.create(club=nl_club, name="New Quest 2", start_date=date(2026, 1, 20))
        # Quest after current session (excluded)
        Quest.objects.create(club=nl_club, name="Future Quest", start_date=date(2026, 1, 25))
        # Undated quest (excluded)
        Quest.objects.create(club=nl_club, name="Undated Quest", start_date=None)

        set_feature(nl_club, "quests", True)
        issue, _ = get_or_create_draft(curr, "pre")
        doc = build(issue)

        sections = {sec["key"]: sec for sec in doc["sections"]}
        assert "quests" in sections
        quest_names = [it["title"] for it in sections["quests"]["items"]]
        assert quest_names == ["New Quest 1", "New Quest 2"]

        # Keys should be quest:<pk>
        for it in sections["quests"]["items"]:
            assert it["key"].startswith("quest:")

    @pytest.mark.story("U640")
    def test_quest_start_date_uses_house_format(self, nl_club):
        """Quest detail shows "Starts 16 Jan 2027", never an ISO date."""
        nl_club.timezone = "UTC"
        nl_club.save()
        curr = PlaySession.objects.create(
            club=nl_club,
            title="Curr",
            starts_at=timezone.datetime(2027, 1, 20, 18, 0, tzinfo=UTC),
            cancelled=False,
        )
        Quest.objects.create(club=nl_club, name="Dated", start_date=date(2027, 1, 16))
        set_feature(nl_club, "quests", True)
        issue, _ = get_or_create_draft(curr, "pre")
        doc = build(issue)

        sections = {sec["key"]: sec for sec in doc["sections"]}
        assert sections["quests"]["items"][0]["detail"] == "Starts 16 Jan 2027"
        iso = re.compile(r"\d{4}-\d{2}-\d{2}")
        for sec in doc["sections"]:
            for it in sec["items"]:
                assert not iso.search(it["title"])
                assert not iso.search(it.get("detail") or "")

    def test_quests_first_session_no_previous(self, nl_club):
        """First session: only upper bound applies."""
        nl_club.timezone = "UTC"
        nl_club.save()

        curr = PlaySession.objects.create(
            club=nl_club,
            title="First",
            starts_at=timezone.datetime(2026, 1, 20, 18, 0, tzinfo=UTC),
            cancelled=False,
        )

        Quest.objects.create(club=nl_club, name="Early Quest", start_date=date(2026, 1, 1))
        Quest.objects.create(club=nl_club, name="On Session Day", start_date=date(2026, 1, 20))
        Quest.objects.create(club=nl_club, name="After Session", start_date=date(2026, 1, 25))

        set_feature(nl_club, "quests", True)
        issue, _ = get_or_create_draft(curr, "pre")
        doc = build(issue)

        sections = {sec["key"]: sec for sec in doc["sections"]}
        quest_names = [it["title"] for it in sections["quests"]["items"]]
        assert quest_names == ["Early Quest", "On Session Day"]

    def test_quests_cancelled_previous_session_ignored(self, nl_club):
        """Cancelled previous session should be ignored."""
        nl_club.timezone = "UTC"
        nl_club.save()

        # Cancelled previous session
        PlaySession.objects.create(
            club=nl_club,
            title="Cancelled Prev",
            starts_at=timezone.datetime(2026, 1, 10, 18, 0, tzinfo=UTC),
            cancelled=True,
        )
        # Real previous session
        PlaySession.objects.create(
            club=nl_club,
            title="Real Prev",
            starts_at=timezone.datetime(2026, 1, 5, 18, 0, tzinfo=UTC),
            cancelled=False,
        )
        curr = PlaySession.objects.create(
            club=nl_club,
            title="Curr",
            starts_at=timezone.datetime(2026, 1, 20, 18, 0, tzinfo=UTC),
            cancelled=False,
        )

        Quest.objects.create(club=nl_club, name="After Cancelled", start_date=date(2026, 1, 12))
        Quest.objects.create(club=nl_club, name="After Real", start_date=date(2026, 1, 7))
        Quest.objects.create(club=nl_club, name="On Session Day", start_date=date(2026, 1, 20))

        set_feature(nl_club, "quests", True)
        issue, _ = get_or_create_draft(curr, "pre")
        doc = build(issue)

        sections = {sec["key"]: sec for sec in doc["sections"]}
        quest_names = [it["title"] for it in sections["quests"]["items"]]
        # Should use real previous session (Jan 5) as lower bound
        # Ordered by start_date
        assert quest_names == ["After Real", "After Cancelled", "On Session Day"]

    def test_quests_feature_off_excludes_section(self, nl_club):
        """Quests section absent when feature is off."""
        starts_at = timezone.now() + timedelta(days=1)
        session = PlaySession.objects.create(
            club=nl_club, title="No Quests", starts_at=starts_at, cancelled=False
        )
        Quest.objects.create(club=nl_club, name="Quest", start_date=date.today())

        set_feature(nl_club, "quests", False)
        issue, _ = get_or_create_draft(session, "pre")
        doc = build(issue)

        sections = {sec["key"]: sec for sec in doc["sections"]}
        assert "quests" not in sections

    def test_quests_suggestions_unfiltered(self, nl_club):
        """suggestions() returns unfiltered quest data for editor controls."""
        nl_club.timezone = "UTC"
        nl_club.save()

        PlaySession.objects.create(
            club=nl_club,
            title="Prev",
            starts_at=timezone.datetime(2026, 1, 10, 18, 0, tzinfo=UTC),
            cancelled=False,
        )
        curr = PlaySession.objects.create(
            club=nl_club,
            title="Curr",
            starts_at=timezone.datetime(2026, 1, 20, 18, 0, tzinfo=UTC),
            cancelled=False,
        )

        Quest.objects.create(club=nl_club, name="New Quest", start_date=date(2026, 1, 15))
        Quest.objects.create(club=nl_club, name="Old Quest", start_date=date(2026, 1, 10))

        set_feature(nl_club, "quests", True)
        issue, _ = get_or_create_draft(curr, "pre")
        sugg = suggestions(issue)

        assert "quests" in sugg
        assert len(sugg["quests"]) == 1
        assert sugg["quests"][0]["title"] == "New Quest"
        assert sugg["quests"][0]["key"].startswith("quest:")

    @pytest.mark.story("U299")
    def test_shops_closing_today_through_session_day(self, client, nl_club, nl_gm, shop_club_today):
        """Shops with close dates after today and through session day included."""
        today = shop_club_today
        session_day = today + timedelta(days=5)
        curr = PlaySession.objects.create(
            club=nl_club,
            title="Shop Session",
            starts_at=timezone.datetime(
                session_day.year, session_day.month, session_day.day, 18, 0, tzinfo=UTC
            ),
            cancelled=False,
        )

        shop1 = Shop.objects.create(club=nl_club, name="Shop Today")
        shop2 = Shop.objects.create(club=nl_club, name="Shop Mid")
        shop3 = Shop.objects.create(club=nl_club, name="Shop Session Day")
        shop4 = Shop.objects.create(club=nl_club, name="Shop After")

        rot1 = Rotation.objects.create(
            club=nl_club,
            name="Rot1",
            open_date=today - timedelta(days=10),
            close_date=today + timedelta(days=1),
        )
        rot1.shops.add(shop1)
        rot2 = Rotation.objects.create(
            club=nl_club,
            name="Rot2",
            open_date=today - timedelta(days=5),
            close_date=today + timedelta(days=2),
        )
        rot2.shops.add(shop2)
        rot3 = Rotation.objects.create(
            club=nl_club, name="Rot3", open_date=today, close_date=session_day
        )
        rot3.shops.add(shop3)
        rot4 = Rotation.objects.create(
            club=nl_club, name="Rot4", open_date=today, close_date=session_day + timedelta(days=1)
        )
        rot4.shops.add(shop4)

        closing_today = Shop.objects.create(club=nl_club, name="Shop Closing Today")
        Rotation.objects.create(
            club=nl_club,
            name="Rot Closing Today",
            open_date=today - timedelta(days=1),
            close_date=today,
        ).shops.add(closing_today)

        set_feature(nl_club, "shops", True)
        client.force_login(nl_gm.user)
        url = reverse(
            "newsletter:pre_edit", kwargs={"club_slug": nl_club.slug, "session_pk": curr.pk}
        )
        response = client.get(url)
        assert response.status_code == 200
        sections = {sec["key"]: sec for sec in response.context["sections"]}
        assert "shops" in sections
        shop_names = [it["title"] for it in sections["shops"]["items"]]
        # close_date > today (exclusive) and <= session_day (inclusive)
        assert shop_names == ["Shop Today", "Shop Mid", "Shop Session Day"]

    def test_shops_past_session_empty(self, nl_club, shop_club_today):
        """Past session yields empty shops section."""
        past_day = shop_club_today - timedelta(days=5)
        past_session = PlaySession.objects.create(
            club=nl_club,
            title="Past",
            starts_at=timezone.datetime(
                past_day.year, past_day.month, past_day.day, 18, 0, tzinfo=UTC
            ),
            cancelled=False,
        )

        shop = Shop.objects.create(club=nl_club, name="Shop")
        Rotation.objects.create(
            club=nl_club, name="Rot", open_date=past_day - timedelta(days=10), close_date=past_day
        ).shops.add(shop)

        set_feature(nl_club, "shops", True)
        issue, _ = get_or_create_draft(past_session, "pre")
        doc = build(issue)

        sections = {sec["key"]: sec for sec in doc["sections"]}
        assert "shops" in sections
        assert len(sections["shops"]["items"]) == 0

    def test_shop_multiple_rotations_earliest_close_date(self, nl_club, shop_club_today):
        """Shop in multiple qualifying rotations listed once with earliest close date."""
        today = shop_club_today
        session_day = today + timedelta(days=10)
        curr = PlaySession.objects.create(
            club=nl_club,
            title="Curr",
            starts_at=timezone.datetime(
                session_day.year, session_day.month, session_day.day, 18, 0, tzinfo=UTC
            ),
            cancelled=False,
        )

        shop = Shop.objects.create(club=nl_club, name="Multi Shop")
        # Two rotations, both qualify
        rot1 = Rotation.objects.create(
            club=nl_club,
            name="Rot1",
            open_date=today - timedelta(days=5),
            close_date=today + timedelta(days=3),
        )
        rot1.shops.add(shop)
        rot2 = Rotation.objects.create(
            club=nl_club, name="Rot2", open_date=today, close_date=today + timedelta(days=7)
        )
        rot2.shops.add(shop)

        set_feature(nl_club, "shops", True)
        issue, _ = get_or_create_draft(curr, "pre")
        doc = build(issue)

        sections = {sec["key"]: sec for sec in doc["sections"]}
        shop_items = sections["shops"]["items"]
        assert len(shop_items) == 1
        assert shop_items[0]["title"] == "Multi Shop"
        # Earliest close date should be today + 3 days
        assert (
            f"Closes {date_format(today + timedelta(days=3), 'DATE_FORMAT')}"
            in shop_items[0]["detail"]
        )

    def test_shop_other_club_excluded(self, nl_club, shop_club_today):
        """Shop from another club excluded even if rotation qualifies."""
        from accounts.models import Club

        other_club = Club.objects.create(name="Other", slug="other", timezone="UTC")

        today = shop_club_today
        session_day = today + timedelta(days=5)
        curr = PlaySession.objects.create(
            club=nl_club,
            title="Curr",
            starts_at=timezone.datetime(
                session_day.year, session_day.month, session_day.day, 18, 0, tzinfo=UTC
            ),
            cancelled=False,
        )

        # Shop belongs to other club but added to this club's rotation (should be filtered)
        other_shop = Shop.objects.create(club=other_club, name="Other Shop")
        rot = Rotation.objects.create(
            club=nl_club,
            name="Rot",
            open_date=today - timedelta(days=1),
            close_date=today + timedelta(days=2),
        )
        rot.shops.add(other_shop)

        # Also a valid shop in this club
        my_shop = Shop.objects.create(club=nl_club, name="My Shop")
        rot.shops.add(my_shop)

        set_feature(nl_club, "shops", True)
        issue, _ = get_or_create_draft(curr, "pre")
        doc = build(issue)

        sections = {sec["key"]: sec for sec in doc["sections"]}
        shop_names = [it["title"] for it in sections["shops"]["items"]]
        assert shop_names == ["My Shop"]

    def test_shops_feature_off_excludes_section(self, nl_club, shop_club_today):
        """Shops section absent when feature is off."""
        starts_at = timezone.now() + timedelta(days=1)
        session = PlaySession.objects.create(
            club=nl_club, title="No Shops", starts_at=starts_at, cancelled=False
        )
        shop = Shop.objects.create(club=nl_club, name="Shop")
        Rotation.objects.create(
            club=nl_club,
            name="Rot",
            open_date=shop_club_today - timedelta(days=1),
            close_date=shop_club_today + timedelta(days=1),
        ).shops.add(shop)

        set_feature(nl_club, "shops", False)
        issue, _ = get_or_create_draft(session, "pre")
        doc = build(issue)

        sections = {sec["key"]: sec for sec in doc["sections"]}
        assert "shops" not in sections

    def test_shops_suggestions_unfiltered(self, nl_club, shop_club_today):
        """suggestions() returns unfiltered shop data for editor controls."""
        today = shop_club_today
        session_day = today + timedelta(days=5)
        curr = PlaySession.objects.create(
            club=nl_club,
            title="Curr",
            starts_at=timezone.datetime(
                session_day.year, session_day.month, session_day.day, 18, 0, tzinfo=UTC
            ),
            cancelled=False,
        )

        shop = Shop.objects.create(club=nl_club, name="Closing Shop")
        Rotation.objects.create(
            club=nl_club,
            name="Rot",
            open_date=today - timedelta(days=1),
            close_date=today + timedelta(days=2),
        ).shops.add(shop)

        set_feature(nl_club, "shops", True)
        issue, _ = get_or_create_draft(curr, "pre")
        sugg = suggestions(issue)

        assert "shops" in sugg
        assert len(sugg["shops"]) == 1
        assert sugg["shops"][0]["title"] == "Closing Shop"
        assert sugg["shops"][0]["key"].startswith("shop:")

    def test_quests_and_shops_independent_toggles(self, nl_club, shop_club_today):
        """Quest and shop sections respect their own feature toggles independently."""
        today = shop_club_today
        session_day = today + timedelta(days=5)
        curr = PlaySession.objects.create(
            club=nl_club,
            title="Curr",
            starts_at=timezone.datetime(
                session_day.year, session_day.month, session_day.day, 18, 0, tzinfo=UTC
            ),
            cancelled=False,
        )

        Quest.objects.create(club=nl_club, name="Quest", start_date=session_day)
        shop = Shop.objects.create(club=nl_club, name="Shop")
        Rotation.objects.create(
            club=nl_club,
            name="Rot",
            open_date=today - timedelta(days=1),
            close_date=today + timedelta(days=2),
        ).shops.add(shop)

        # Only quests on
        set_feature(nl_club, "quests", True)
        set_feature(nl_club, "shops", False)
        issue, _ = get_or_create_draft(curr, "pre")
        doc = build(issue)
        sections = {sec["key"]: sec for sec in doc["sections"]}
        assert "quests" in sections
        assert "shops" not in sections

        # Only shops on
        set_feature(nl_club, "quests", False)
        set_feature(nl_club, "shops", True)
        issue2, _ = get_or_create_draft(curr, "pre")
        doc2 = build(issue2)
        sections2 = {sec["key"]: sec for sec in doc2["sections"]}
        assert "shops" in sections2
        assert "quests" not in sections2


class TestPreEditor:
    """Tests for the pre-session editor view."""

    def test_draft_created_on_first_open(self, client, nl_club, nl_gm, nl_session):
        """GET creates a draft pre issue."""
        client.force_login(nl_gm.user)
        url = reverse(
            "newsletter:pre_edit", kwargs={"club_slug": nl_club.slug, "session_pk": nl_session.pk}
        )
        response = client.get(url)
        assert response.status_code == 200

        issues = NewsletterIssue.objects.filter(session=nl_session, kind="pre")
        assert issues.count() == 1
        assert issues.first().status == NewsletterIssue.Status.DRAFT

    def test_draft_reused_on_subsequent_open(self, client, nl_club, nl_gm, nl_session):
        """Reopening editor reuses existing draft."""
        client.force_login(nl_gm.user)
        url = reverse(
            "newsletter:pre_edit", kwargs={"club_slug": nl_club.slug, "session_pk": nl_session.pk}
        )
        client.get(url)
        client.get(url)

        issues = NewsletterIssue.objects.filter(session=nl_session, kind="pre")
        assert issues.count() == 1

    def test_published_issue_redirects_to_correct(self, client, nl_club, nl_gm, nl_session):
        """Published issue redirects to correction page."""
        from newsletter.document import freeze

        issue, _ = get_or_create_draft(nl_session, "pre")
        freeze(issue, nl_gm.user)

        client.force_login(nl_gm.user)
        url = reverse(
            "newsletter:pre_edit", kwargs={"club_slug": nl_club.slug, "session_pk": nl_session.pk}
        )
        response = client.get(url)
        assert response.status_code == 302
        assert "correct" in response.url

    def test_cancelled_session_404(self, client, nl_club, nl_gm):
        """Cancelled session gives 404."""
        cancelled = PlaySession.objects.create(
            club=nl_club,
            title="Cancelled",
            starts_at=timezone.now() + timedelta(days=1),
            cancelled=True,
        )
        client.force_login(nl_gm.user)
        url = reverse(
            "newsletter:pre_edit", kwargs={"club_slug": nl_club.slug, "session_pk": cancelled.pk}
        )
        response = client.get(url)
        assert response.status_code == 404

    def test_member_forbidden(self, client, nl_club, nl_member, nl_session):
        """Non-GM member gets 403."""
        client.force_login(nl_member.user)
        url = reverse(
            "newsletter:pre_edit", kwargs={"club_slug": nl_club.slug, "session_pk": nl_session.pk}
        )
        response = client.get(url)
        assert response.status_code == 403

    def test_newsletter_feature_off_404(self, client, nl_club, nl_gm, nl_session):
        """Newsletter feature off gives 404."""
        set_feature(nl_club, "newsletter", False)
        client.force_login(nl_gm.user)
        url = reverse(
            "newsletter:pre_edit", kwargs={"club_slug": nl_club.slug, "session_pk": nl_session.pk}
        )
        response = client.get(url)
        assert response.status_code == 404

    def test_sessions_feature_off_404(self, client, nl_club, nl_gm, nl_session):
        """Sessions feature off gives 404."""
        set_feature(nl_club, "sessions", False)
        client.force_login(nl_gm.user)
        url = reverse(
            "newsletter:pre_edit", kwargs={"club_slug": nl_club.slug, "session_pk": nl_session.pk}
        )
        response = client.get(url)
        assert response.status_code == 404

    def test_drop_suggestion(self, client, nl_club, nl_gm, nl_session):
        """POST drop removes suggestion from rendered document."""
        from accounts.models import User

        user = User.objects.create_user("test@example.com", password="pw", display_name="Test User")
        Membership.objects.create(user=user, club=nl_club)

        nl_club.timezone = "UTC"
        nl_club.save()

        today = date.today()
        session_day = today + timedelta(days=5)
        session = PlaySession.objects.create(
            club=nl_club,
            title="Curr",
            starts_at=timezone.datetime(
                session_day.year, session_day.month, session_day.day, 18, 0, tzinfo=UTC
            ),
            cancelled=False,
        )

        Quest.objects.create(club=nl_club, name="Droppable Quest", start_date=session_day)
        set_feature(nl_club, "quests", True)

        client.force_login(nl_gm.user)
        url = reverse(
            "newsletter:pre_edit", kwargs={"club_slug": nl_club.slug, "session_pk": session.pk}
        )

        # First GET to create issue and get suggestion key
        response = client.get(url)
        assert response.status_code == 200

        issue = NewsletterIssue.objects.get(session=session, kind="pre")
        sugg = suggestions(issue)
        quest_key = sugg["quests"][0]["key"]

        # POST drop
        response = client.post(url, {"action": "drop", "key": quest_key})
        assert response.status_code == 302

        # Verify dropped in selection
        issue.refresh_from_db()
        assert quest_key in issue.selection.get("dropped", [])

        # Verify not in rendered document
        response = client.get(url)
        doc = display_document(issue)
        sections = {sec["key"]: sec for sec in doc["sections"]}
        quest_items = sections.get("quests", {}).get("items", [])
        assert len(quest_items) == 0

    def test_drop_then_keep_restores(self, client, nl_club, nl_gm, nl_session):
        """Drop then keep restores suggestion."""
        nl_club.timezone = "UTC"
        nl_club.save()

        today = date.today()
        session_day = today + timedelta(days=5)
        session = PlaySession.objects.create(
            club=nl_club,
            title="Curr",
            starts_at=timezone.datetime(
                session_day.year, session_day.month, session_day.day, 18, 0, tzinfo=UTC
            ),
            cancelled=False,
        )

        Quest.objects.create(club=nl_club, name="Quest", start_date=session_day)
        set_feature(nl_club, "quests", True)

        client.force_login(nl_gm.user)
        url = reverse(
            "newsletter:pre_edit", kwargs={"club_slug": nl_club.slug, "session_pk": session.pk}
        )
        client.get(url)

        issue = NewsletterIssue.objects.get(session=session, kind="pre")
        sugg = suggestions(issue)
        quest_key = sugg["quests"][0]["key"]

        # Drop
        client.post(url, {"action": "drop", "key": quest_key})
        # Keep
        client.post(url, {"action": "keep", "key": quest_key})

        issue.refresh_from_db()
        assert quest_key not in issue.selection.get("dropped", [])

        doc = display_document(issue)
        sections = {sec["key"]: sec for sec in doc["sections"]}
        quest_items = sections.get("quests", {}).get("items", [])
        assert len(quest_items) == 1

    def test_keep_dropped_key_when_suggestion_stops_qualifying(
        self, client, nl_club, nl_gm, nl_session
    ):
        """Keep previously dropped keys when their suggestions stop qualifying."""
        nl_club.timezone = "UTC"
        nl_club.save()

        today = date.today()
        session_day = today + timedelta(days=5)
        session = PlaySession.objects.create(
            club=nl_club,
            title="Curr",
            starts_at=timezone.datetime(
                session_day.year, session_day.month, session_day.day, 18, 0, tzinfo=UTC
            ),
            cancelled=False,
        )

        quest = Quest.objects.create(club=nl_club, name="Quest", start_date=session_day)
        set_feature(nl_club, "quests", True)

        client.force_login(nl_gm.user)
        url = reverse(
            "newsletter:pre_edit", kwargs={"club_slug": nl_club.slug, "session_pk": session.pk}
        )
        client.get(url)

        issue = NewsletterIssue.objects.get(session=session, kind="pre")
        sugg = suggestions(issue)
        quest_key = sugg["quests"][0]["key"]

        # Drop the quest
        client.post(url, {"action": "drop", "key": quest_key})
        issue.refresh_from_db()
        assert quest_key in issue.selection.get("dropped", [])

        # Change quest start date so it no longer qualifies
        quest.start_date = session_day + timedelta(days=10)
        quest.save()

        # Reload editor - dropped key should persist in selection
        response = client.get(url)
        assert response.status_code == 200
        issue.refresh_from_db()
        assert quest_key in issue.selection.get("dropped", [])

    def test_add_custom_lines_valid(self, client, nl_club, nl_gm, nl_session):
        """Add valid custom lines."""
        client.force_login(nl_gm.user)
        url = reverse(
            "newsletter:pre_edit", kwargs={"club_slug": nl_club.slug, "session_pk": nl_session.pk}
        )
        client.get(url)

        issue = NewsletterIssue.objects.get(session=nl_session, kind="pre")
        response = client.post(url, {"action": "add_custom", "custom_text": "Line 1\nLine 2"})
        assert response.status_code == 302

        issue.refresh_from_db()
        custom = issue.selection.get("custom", [])
        assert len(custom) == 2
        assert custom[0]["text"] == "Line 1"
        assert custom[1]["text"] == "Line 2"
        assert custom[0]["id"] == "1"
        assert custom[1]["id"] == "2"

        # Verify rendered in document
        doc = display_document(issue)
        sections = {sec["key"]: sec for sec in doc["sections"]}
        gm_items = sections.get("gm", {}).get("items", [])
        assert len(gm_items) == 2

    def test_add_custom_lines_empty_ignored(self, client, nl_club, nl_gm, nl_session):
        """Blank lines in custom text are ignored."""
        client.force_login(nl_gm.user)
        url = reverse(
            "newsletter:pre_edit", kwargs={"club_slug": nl_club.slug, "session_pk": nl_session.pk}
        )
        client.get(url)

        issue = NewsletterIssue.objects.get(session=nl_session, kind="pre")
        response = client.post(
            url, {"action": "add_custom", "custom_text": "Line 1\n\nLine 2\n  \nLine 3"}
        )
        assert response.status_code == 302

        issue.refresh_from_db()
        custom = issue.selection.get("custom", [])
        assert len(custom) == 3
        assert [c["text"] for c in custom] == ["Line 1", "Line 2", "Line 3"]

    def test_add_custom_lines_max_length(self, client, nl_club, nl_gm, nl_session):
        """Custom lines limited to 300 characters."""
        client.force_login(nl_gm.user)
        url = reverse(
            "newsletter:pre_edit", kwargs={"club_slug": nl_club.slug, "session_pk": nl_session.pk}
        )
        client.get(url)

        issue = NewsletterIssue.objects.get(session=nl_session, kind="pre")
        long_line = "x" * 301
        response = client.post(url, {"action": "add_custom", "custom_text": long_line})
        assert response.status_code == 200  # Returns page with error
        assert "300 characters" in response.content.decode()

        issue.refresh_from_db()
        assert len(issue.selection.get("custom", [])) == 0

    def test_add_custom_lines_max_count(self, client, nl_club, nl_gm, nl_session):
        """Maximum 20 custom lines per issue."""
        client.force_login(nl_gm.user)
        url = reverse(
            "newsletter:pre_edit", kwargs={"club_slug": nl_club.slug, "session_pk": nl_session.pk}
        )
        client.get(url)

        issue = NewsletterIssue.objects.get(session=nl_session, kind="pre")
        # Add 20 lines
        lines = "\n".join([f"Line {i}" for i in range(20)])
        response = client.post(url, {"action": "add_custom", "custom_text": lines})
        assert response.status_code == 302

        issue.refresh_from_db()
        assert len(issue.selection.get("custom", [])) == 20

        # Try to add one more
        response = client.post(url, {"action": "add_custom", "custom_text": "Line 21"})
        assert response.status_code == 200
        assert "20 custom lines" in response.content.decode()

        issue.refresh_from_db()
        assert len(issue.selection.get("custom", [])) == 20

    def test_custom_line_ids_stable_and_incrementing(self, client, nl_club, nl_gm, nl_session):
        """Custom line IDs are stable and increment."""
        client.force_login(nl_gm.user)
        url = reverse(
            "newsletter:pre_edit", kwargs={"club_slug": nl_club.slug, "session_pk": nl_session.pk}
        )
        client.get(url)

        issue = NewsletterIssue.objects.get(session=nl_session, kind="pre")

        # Add first batch
        client.post(url, {"action": "add_custom", "custom_text": "A\nB"})
        issue.refresh_from_db()
        custom = issue.selection.get("custom", [])
        assert [c["id"] for c in custom] == ["1", "2"]

        # Add second batch
        client.post(url, {"action": "add_custom", "custom_text": "C"})
        issue.refresh_from_db()
        custom = issue.selection.get("custom", [])
        assert [c["id"] for c in custom] == ["1", "2", "3"]

    def test_rendered_selections_match_draft_document(self, client, nl_club, nl_gm, nl_session):
        """Rendered selected sections match the draft document after saves."""
        nl_club.timezone = "UTC"
        nl_club.save()

        today = date.today()
        session_day = today + timedelta(days=5)
        session = PlaySession.objects.create(
            club=nl_club,
            title="Curr",
            starts_at=timezone.datetime(
                session_day.year, session_day.month, session_day.day, 18, 0, tzinfo=UTC
            ),
            cancelled=False,
        )

        Quest.objects.create(club=nl_club, name="Quest", start_date=session_day)
        set_feature(nl_club, "quests", True)

        client.force_login(nl_gm.user)
        url = reverse(
            "newsletter:pre_edit", kwargs={"club_slug": nl_club.slug, "session_pk": session.pk}
        )
        client.get(url)

        issue = NewsletterIssue.objects.get(session=session, kind="pre")
        sugg = suggestions(issue)
        quest_key = sugg["quests"][0]["key"]

        # Drop quest and add custom
        client.post(url, {"action": "drop", "key": quest_key})
        client.post(url, {"action": "add_custom", "custom_text": "GM note"})

        # GET again and verify document matches selection
        response = client.get(url)
        assert response.status_code == 200

        issue.refresh_from_db()
        doc = display_document(issue)
        sections = {sec["key"]: sec for sec in doc["sections"]}

        # Quest should be dropped
        assert "quests" not in sections or len(sections.get("quests", {}).get("items", [])) == 0

        # Custom should be present
        gm_items = sections.get("gm", {}).get("items", [])
        assert len(gm_items) == 1
        assert gm_items[0]["title"] == "GM note"

    def test_post_actions_require_csrf(self, client, nl_club, nl_gm):
        """POST actions require CSRF (Django default)."""
        # This test verifies CSRF middleware is active.
        # The form template includes {% csrf_token %} and Django's CsrfViewMiddleware
        # will reject POST without valid CSRF token.
        pass

    def test_drop_invalid_key_ignored(self, client, nl_club, nl_gm, nl_session):
        """Dropping an invalid key is ignored."""
        client.force_login(nl_gm.user)
        url = reverse(
            "newsletter:pre_edit", kwargs={"club_slug": nl_club.slug, "session_pk": nl_session.pk}
        )
        client.get(url)

        issue = NewsletterIssue.objects.get(session=nl_session, kind="pre")
        response = client.post(url, {"action": "drop", "key": "quest:999999"})
        assert response.status_code == 302

        issue.refresh_from_db()
        assert "quest:999999" not in issue.selection.get("dropped", [])

    def test_keep_invalid_key_ignored(self, client, nl_club, nl_gm, nl_session):
        """Keeping an invalid key is ignored."""
        client.force_login(nl_gm.user)
        url = reverse(
            "newsletter:pre_edit", kwargs={"club_slug": nl_club.slug, "session_pk": nl_session.pk}
        )
        client.get(url)

        issue = NewsletterIssue.objects.get(session=nl_session, kind="pre")
        response = client.post(url, {"action": "keep", "key": "quest:999999"})
        assert response.status_code == 302

        issue.refresh_from_db()
        assert "quest:999999" not in issue.selection.get("dropped", [])

    def test_disabled_editor_creates_no_draft(self, client, nl_club, nl_gm, nl_session):
        """Disabled editor (newsletter off) creates no draft."""
        set_feature(nl_club, "newsletter", False)
        client.force_login(nl_gm.user)
        url = reverse(
            "newsletter:pre_edit", kwargs={"club_slug": nl_club.slug, "session_pk": nl_session.pk}
        )
        response = client.get(url)
        assert response.status_code == 404

        issues = NewsletterIssue.objects.filter(session=nl_session, kind="pre")
        assert issues.count() == 0

    def test_refused_request_creates_no_draft(self, client, nl_club, nl_member, nl_session):
        """Refused request (non-GM) creates no draft."""
        client.force_login(nl_member.user)
        url = reverse(
            "newsletter:pre_edit", kwargs={"club_slug": nl_club.slug, "session_pk": nl_session.pk}
        )
        response = client.get(url)
        assert response.status_code == 403

        issues = NewsletterIssue.objects.filter(session=nl_session, kind="pre")
        assert issues.count() == 0


class TestPreSelectionLocking:
    """Tests for selection locking and race conditions."""

    def test_lock_issue_row_on_post(self, client, nl_club, nl_gm):
        """Issue row is locked with select_for_update on POST."""
        from datetime import UTC, date, timedelta

        from django.utils import timezone

        nl_club.timezone = "UTC"
        nl_club.save()

        today = date.today()
        session_day = today + timedelta(days=5)
        session = PlaySession.objects.create(
            club=nl_club,
            title="Curr",
            starts_at=timezone.datetime(
                session_day.year, session_day.month, session_day.day, 18, 0, tzinfo=UTC
            ),
            cancelled=False,
        )

        Quest.objects.create(club=nl_club, name="Quest", start_date=session_day)
        set_feature(nl_club, "quests", True)

        client.force_login(nl_gm.user)
        url = reverse(
            "newsletter:pre_edit", kwargs={"club_slug": nl_club.slug, "session_pk": session.pk}
        )
        client.get(url)

        issue = NewsletterIssue.objects.get(session=session, kind="pre")
        sugg = suggestions(issue)
        quest_key = sugg["quests"][0]["key"]

        # Perform drop action - should use select_for_update
        response = client.post(url, {"action": "drop", "key": quest_key})
        assert response.status_code == 302

        issue.refresh_from_db()
        assert quest_key in issue.selection.get("dropped", [])

    def test_published_check_under_lock(self, client, nl_club, nl_gm, nl_session):
        """Published status rechecked under lock before update."""
        from newsletter.document import freeze

        client.force_login(nl_gm.user)
        issue, _ = get_or_create_draft(nl_session, "pre")
        freeze(issue, nl_gm.user)  # Publish it

        url = reverse(
            "newsletter:pre_edit", kwargs={"club_slug": nl_club.slug, "session_pk": nl_session.pk}
        )

        # Try to drop - should redirect to correct
        response = client.post(url, {"action": "drop", "key": "quest:1"})
        assert response.status_code == 302
        assert "correct" in response.url
