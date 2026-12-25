"""Tests for session reminders and cancel/change notices (E5)."""

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import Club, JoinRequest, Membership, User
from mail.models import EmailMessage, EmailPreference
from mail.reminders import send_reminders
from play_sessions.models import PlayerRSVP, PlaySession
from player_characters.models import Character

pytestmark = [pytest.mark.django_db]


def _make_club_and_members(suffix: str, tz="America/New_York"):
    """Create a club, admin user, member users, memberships, and characters."""
    club = Club.objects.create(
        name=f"Reminder Club {suffix}",
        slug=f"reminder-club-{suffix}",
        timezone=tz,
    )
    # Create ClubMailSettings with default reminder_days
    from mail.models import ClubMailSettings

    ClubMailSettings.objects.create(club=club)
    admin_user = User.objects.create_user(
        email=f"admin{suffix}@test.com", password="pass12345678", display_name=f"Admin {suffix}"
    )
    admin_membership = Membership.objects.create(user=admin_user, club=club, is_club_admin=True)

    member1_user = User.objects.create_user(
        email=f"member1{suffix}@test.com",
        password="pass12345678",
        display_name=f"Member One {suffix}",
    )
    member1_membership = Membership.objects.create(user=member1_user, club=club)

    member2_user = User.objects.create_user(
        email=f"member2{suffix}@test.com",
        password="pass12345678",
        display_name=f"Member Two {suffix}",
    )
    member2_membership = Membership.objects.create(user=member2_user, club=club)

    char1 = Character.objects.create(name=f"Hero One {suffix}", club=club, owner=member1_membership)
    char2 = Character.objects.create(name=f"Hero Two {suffix}", club=club, owner=member1_membership)
    char3 = Character.objects.create(
        name=f"Hero Three {suffix}", club=club, owner=member2_membership
    )

    return {
        "club": club,
        "admin_user": admin_user,
        "admin_membership": admin_membership,
        "member1_user": member1_user,
        "member1_membership": member1_membership,
        "member2_user": member2_user,
        "member2_membership": member2_membership,
        "char1": char1,
        "char2": char2,
        "char3": char3,
    }


def _make_session(
    club,
    gm_membership,
    days_from_now=3,
    title="Test Session",
    cancelled=False,
    location="Virtual",
):
    """Create a play session starting at the given days from now (same time as now)."""
    # Create session at now + days, so it falls in the reminder window
    now = timezone.now()
    starts_at = now + timedelta(days=days_from_now)
    ends_at = starts_at + timedelta(hours=3)

    session = PlaySession.objects.create(
        club=club,
        title=title,
        starts_at=starts_at,
        ends_at=ends_at,
        location=location,
        cancelled=cancelled,
    )
    return session


def _enable_reminder(membership):
    """Enable reminder preference for a membership."""
    EmailPreference.objects.create(
        membership=membership,
        kind=EmailPreference.Kind.REMINDER,
        enabled=True,
    )


def _disable_reminder(membership):
    """Disable reminder preference for a membership."""
    EmailPreference.objects.create(
        membership=membership,
        kind=EmailPreference.Kind.REMINDER,
        enabled=False,
    )


def _enable_notice(membership):
    """Enable notice preference for a membership."""
    EmailPreference.objects.create(
        membership=membership,
        kind=EmailPreference.Kind.NOTICE,
        enabled=True,
    )


def _disable_notice(membership):
    """Disable notice preference for a membership."""
    EmailPreference.objects.create(
        membership=membership,
        kind=EmailPreference.Kind.NOTICE,
        enabled=False,
    )


# --- Reminder job tests ---


def test_default_reminder_3_days_before():
    """Default one reminder 3 days before session."""
    data = _make_club_and_members("1")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    # Default reminder_days is [3]
    _make_session(club, gm, days_from_now=3, title="Test Session")
    _enable_reminder(member1_mem)
    _enable_reminder(member2_mem)

    send_reminders()

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    # admin + member1 + member2 (all members, none opted out or said no)
    assert messages.count() == 3

    # Check subject
    for msg in messages:
        assert msg.subject.endswith(" – are you coming?")
        assert msg.subject.startswith(club.name)
        assert msg.club == club


def test_run_twice_sends_once():
    """Running the job twice sends only once (dedupe)."""
    data = _make_club_and_members("2")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)
    _disable_reminder(member2_mem)  # Disable for member2 to isolate test

    send_reminders()
    send_reminders()

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    # admin + member1 (member2 opted out); dedupe keeps one each
    assert messages.count() == 2


def test_member_who_said_no_is_skipped():
    """Member who answered 'no' via PlayerRSVP is skipped."""
    data = _make_club_and_members("3")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)
    _enable_reminder(member2_mem)

    # member2 answers no (per-player RSVP)
    PlayerRSVP.objects.create(
        session=session,
        member=member2_mem,
        answer=PlayerRSVP.Answer.NO,
        answered_by=data["member2_user"],
    )

    send_reminders()

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    # admin + member1 (member2 said no); dedupe keeps one each
    assert messages.count() == 2
    user_emails = {msg.user.email for msg in messages}
    assert data["admin_user"].email in user_emails
    assert data["member1_user"].email in user_emails
    assert data["member2_user"].email not in user_emails


def test_member_with_no_characters_gets_reminder():
    """Member with no characters gets a reminder if they have not answered 'no'."""
    data = _make_club_and_members("13")
    club = data["club"]
    gm = data["admin_membership"]

    # Create a member with no characters
    member3_user = User.objects.create_user(
        email="member3@test.com", password="pass12345678", display_name="Member Three"
    )
    member3_membership = Membership.objects.create(user=member3_user, club=club)
    _enable_reminder(member3_membership)

    # Existing members
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]
    _enable_reminder(member1_mem)
    _disable_reminder(member2_mem)  # Disable for member2 to isolate test

    _make_session(club, gm, days_from_now=3)

    send_reminders()

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    # admin + member1 + member3 (no characters, not answered no) get reminders
    assert messages.count() == 3
    user_emails = {msg.user.email for msg in messages}
    assert data["admin_user"].email in user_emails
    assert data["member1_user"].email in user_emails
    assert member3_user.email in user_emails


def test_member_who_said_no_with_no_characters_is_skipped():
    """Member with no characters who answered 'no' is skipped."""
    data = _make_club_and_members("13b")
    club = data["club"]
    gm = data["admin_membership"]

    # Member with no characters who answered no
    member3_user = User.objects.create_user(
        email="member3b@test.com", password="pass12345678", display_name="Member Three B"
    )
    member3_membership = Membership.objects.create(user=member3_user, club=club)
    _enable_reminder(member3_membership)

    member1_mem = data["member1_membership"]
    _enable_reminder(member1_mem)

    session = _make_session(club, gm, days_from_now=3)
    PlayerRSVP.objects.create(
        session=session,
        member=member3_membership,
        answer=PlayerRSVP.Answer.NO,
        answered_by=member3_user,
    )

    send_reminders()

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    # admin + member1 + member2 (member2 defaults to on; member3 said no)
    assert messages.count() == 3
    user_emails = {msg.user.email for msg in messages}
    assert data["admin_user"].email in user_emails
    assert data["member1_user"].email in user_emails
    assert data["member2_user"].email in user_emails
    assert member3_user.email not in user_emails


def test_member_with_some_chars_not_no_gets_reminder():
    """Member who answered 'maybe' (not 'no') gets a reminder regardless of characters."""
    data = _make_club_and_members("3b")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)
    _disable_reminder(member2_mem)  # Disable for member2 to isolate test

    # member1 answers maybe
    PlayerRSVP.objects.create(
        session=session,
        member=member1_mem,
        answer=PlayerRSVP.Answer.MAYBE,
        answered_by=data["member1_user"],
    )

    send_reminders()

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    # admin + member1 (member2 opted out)
    assert messages.count() == 2
    user_emails = {msg.user.email for msg in messages}
    assert data["admin_user"].email in user_emails
    assert data["member1_user"].email in user_emails


def test_opted_out_skipped():
    """Opted-out member (EmailPreference reminder enabled=False) is skipped."""
    data = _make_club_and_members("4")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)
    _disable_reminder(member2_mem)  # Opted out

    send_reminders()

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    # admin + member1 (member2 opted out)
    assert messages.count() == 2
    user_emails = {msg.user.email for msg in messages}
    assert data["admin_user"].email in user_emails
    assert data["member1_user"].email in user_emails
    assert data["member2_user"].email not in user_emails


def test_no_preference_defaults_to_on():
    """No EmailPreference row means reminders are on by default."""
    data = _make_club_and_members("5")
    club = data["club"]
    gm = data["admin_membership"]
    data["member1_membership"]
    data["member2_membership"]

    _make_session(club, gm, days_from_now=3)
    # No EmailPreference created for either member

    send_reminders()

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    # admin + both members (all default on)
    assert messages.count() == 3
    user_emails = {msg.user.email for msg in messages}
    assert data["admin_user"].email in user_emails
    assert data["member1_user"].email in user_emails
    assert data["member2_user"].email in user_emails


def test_cancelled_session_sends_cancel_notice():
    """Cancelled session emails every active member who did not answer No."""
    data = _make_club_and_members("6")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)
    _enable_reminder(member2_mem)
    _enable_notice(member1_mem)
    _enable_notice(member2_mem)

    # Send reminders first (creates NoticeSent)
    send_reminders()
    assert EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER).count() == 3

    # member1 says yes (PlayerRSVP)
    PlayerRSVP.objects.create(
        session=session,
        member=member1_mem,
        answer=PlayerRSVP.Answer.YES,
        answered_by=data["member1_user"],
    )

    # Now cancel the session
    session.cancelled = True
    session.save()

    # Should send cancel to admin + member1 (reminder + yes) + member2 (reminder only)
    cancel_messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.CANCEL)
    assert cancel_messages.count() == 3

    # Check subject
    for msg in cancel_messages:
        assert msg.subject.endswith("session canceled")


def test_cancelled_notice_sent_once():
    """Cancel notice sent only once per user (dedupe)."""
    data = _make_club_and_members("7")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)
    _enable_notice(member1_mem)
    _disable_reminder(member2_mem)
    _disable_notice(member2_mem)

    send_reminders()

    PlayerRSVP.objects.create(
        session=session,
        member=member1_mem,
        answer=PlayerRSVP.Answer.YES,
        answered_by=data["member1_user"],
    )

    # Cancel twice
    session.cancelled = True
    session.save()
    session.save()  # Second save, should not send again

    cancel_messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.CANCEL)
    # admin + member1 (member2 opted out); dedupe one per user
    assert cancel_messages.count() == 2
    user_emails = {msg.user.email for msg in cancel_messages}
    assert data["admin_user"].email in user_emails
    assert data["member1_user"].email in user_emails


def test_changed_session_sends_change_notice():
    """Changed start time sends session_changed to eligible members."""
    data = _make_club_and_members("8")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)
    _enable_reminder(member2_mem)
    _enable_notice(member1_mem)
    _enable_notice(member2_mem)

    send_reminders()

    # member2 says no
    PlayerRSVP.objects.create(
        session=session,
        member=member2_mem,
        answer=PlayerRSVP.Answer.NO,
        answered_by=data["member2_user"],
    )

    # Change start time (also update end time to maintain constraint)
    from play_sessions.core import from_club_local

    target_date = timezone.now().date() + timedelta(days=3)
    naive_new = timezone.datetime(target_date.year, target_date.month, target_date.day, 20, 0, 0)
    new_start = from_club_local(club, naive_new)

    session.starts_at = new_start
    session.ends_at = new_start + timedelta(hours=3)
    session.save()

    # Should send change to admin + member1 (member2 said no)
    change_messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.CHANGE)
    assert change_messages.count() == 2
    user_emails = {msg.user.email for msg in change_messages}
    assert data["admin_user"].email in user_emails
    assert data["member1_user"].email in user_emails
    assert any(
        msg.subject.endswith("session moved to Thu 7 Jan, 7 PM")
        or "session moved to" in msg.subject
        for msg in change_messages
    )


def test_change_notice_has_calendar_note():
    """The changed email tells subscribers their calendar feed updates by itself."""
    data = _make_club_and_members("8")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)
    _enable_reminder(member2_mem)
    _enable_notice(member1_mem)
    _enable_notice(member2_mem)

    send_reminders()

    # member2 says no
    PlayerRSVP.objects.create(
        session=session,
        member=member2_mem,
        answer=PlayerRSVP.Answer.NO,
        answered_by=data["member2_user"],
    )

    # Change start time (also update end time to maintain constraint)
    from play_sessions.core import from_club_local

    target_date = timezone.now().date() + timedelta(days=3)
    naive_new = timezone.datetime(target_date.year, target_date.month, target_date.day, 20, 0, 0)
    new_start = from_club_local(club, naive_new)

    session.starts_at = new_start
    session.ends_at = new_start + timedelta(hours=3)
    session.save()

    note = (
        "If you subscribed to the club's calendar feed, your calendar app will update by itself "
        "after some delay."
    )

    change_messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.CHANGE)
    assert change_messages.count() == 2
    for msg in change_messages:
        payload = msg.payload
        assert payload is not None
        assert note in payload.text
        assert note in payload.html
        # The note comes after the details block and before the footer.
        text = payload.text
        assert text.index("Location:") < text.index(note) < text.index("---")
        html = payload.html
        assert html.index("Location:") < html.index(note) < html.index('class="footer"')


def test_change_notice_dedupe_includes_new_start():
    """Change notice dedupe key includes new start; changing again sends for new time."""
    data = _make_club_and_members("9")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)
    _enable_notice(member1_mem)
    _disable_reminder(member2_mem)
    _disable_notice(member2_mem)

    send_reminders()

    from play_sessions.core import from_club_local

    # First change
    target_date = timezone.now().date() + timedelta(days=3)
    naive_new1 = timezone.datetime(target_date.year, target_date.month, target_date.day, 20, 0, 0)
    new_start1 = from_club_local(club, naive_new1)
    session.starts_at = new_start1
    session.ends_at = new_start1 + timedelta(hours=3)
    session.save()

    # Second change
    naive_new2 = timezone.datetime(target_date.year, target_date.month, target_date.day, 21, 0, 0)
    new_start2 = from_club_local(club, naive_new2)
    session.starts_at = new_start2
    session.ends_at = new_start2 + timedelta(hours=3)
    session.save()

    change_messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.CHANGE)
    # admin + member1, each changed twice (dedupe key includes new start)
    assert change_messages.count() == 4


def test_past_session_sends_nothing():
    """Past sessions send no reminders."""
    data = _make_club_and_members("10")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]

    session = _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)

    # Move session to the past
    session.starts_at = timezone.now() - timedelta(hours=1)
    session.save()

    send_reminders()

    assert EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER).count() == 0


def test_cancelled_session_sends_no_reminder():
    """Cancelled sessions send no reminders."""
    data = _make_club_and_members("11")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]

    _make_session(club, gm, days_from_now=3, cancelled=True)
    _enable_reminder(member1_mem)

    send_reminders()

    assert EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER).count() == 0


def test_time_shown_in_club_zone_across_dst():
    """Times shown in club timezone across a DST date."""
    # Use America/Los_Angeles which has DST
    data = _make_club_and_members("12", tz="America/Los_Angeles")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)
    _disable_reminder(member2_mem)  # Disable for member2 to isolate test

    send_reminders()

    message = EmailMessage.objects.get(kind=EmailMessage.Kind.REMINDER, user=data["member1_user"])
    payload = message.payload

    # Should show time in club timezone (America/Los_Angeles)
    text = payload.text
    assert "PDT" in text or "PST" in text or club.timezone in text


# --- Settings page tests ---


def test_settings_page_get_shows_current_days():
    """GET shows current reminder days (default [3])."""
    from django.test import Client

    data = _make_club_and_members("14")
    club = data["club"]
    admin_user = data["admin_user"]

    client = Client()
    client.force_login(admin_user)

    response = client.get(f"/c/{club.slug}/mail/reminders/")
    assert response.status_code == 200
    assert b"3 days before" in response.content
    # Check checkbox is checked for 3
    assert b'value="3"' in response.content
    assert b"checked" in response.content


def test_settings_page_post_saves_valid_days():
    """POST saves valid days and rejects invalid."""
    from django.test import Client

    data = _make_club_and_members("15")
    club = data["club"]
    admin_user = data["admin_user"]

    client = Client()
    client.force_login(admin_user)

    response = client.post(
        f"/c/{club.slug}/mail/reminders/",
        {"reminder_days": ["1", "5", "99"]},  # 99 is invalid
    )
    assert response.status_code == 302

    from mail.models import ClubMailSettings

    settings_obj = ClubMailSettings.objects.get(club=club)
    assert settings_obj.reminder_days == [1, 5]


def test_settings_page_post_blank_disables_reminders():
    """POST with blank list disables reminders."""
    from django.test import Client

    data = _make_club_and_members("16")
    club = data["club"]
    admin_user = data["admin_user"]

    client = Client()
    client.force_login(admin_user)

    response = client.post(
        f"/c/{club.slug}/mail/reminders/",
        {"reminder_days": []},
    )
    assert response.status_code == 302

    from mail.models import ClubMailSettings

    settings_obj = ClubMailSettings.objects.get(club=club)
    assert settings_obj.reminder_days == []


def test_settings_page_uses_design_system_classes():
    """GET page uses design-system classes, not undefined ones."""
    from django.test import Client

    data = _make_club_and_members("25")
    club = data["club"]
    admin_user = data["admin_user"]

    client = Client()
    client.force_login(admin_user)

    response = client.get(f"/c/{club.slug}/mail/reminders/")
    assert response.status_code == 200
    content = response.content.decode()

    # Undefined classes must not appear
    for bad_class in (
        "wm-checkbox-group",
        "wm-checkbox-label",
        "wm-form-hint",
        "wm-fieldset-legend",
    ):
        assert bad_class not in content

    # Design-system classes must appear
    for good_class in ("wm-fieldset", "wm-check-list", "form-check-input", "form-text"):
        assert good_class in content

    # Exactly 5 form-check rows (one per allowed day)
    assert content.count('class="form-check"') == 5

    # Each checkbox input id has a matching label for
    for day in (1, 2, 3, 5, 7):
        assert f'id="reminder-day-{day}"' in content
        assert f'for="reminder-day-{day}"' in content


def test_settings_page_post_shows_saved_message():
    """POST saves days and shows 'Reminder days saved.' on the page."""
    from django.test import Client

    data = _make_club_and_members("26")
    club = data["club"]
    admin_user = data["admin_user"]

    client = Client()
    client.force_login(admin_user)

    response = client.post(
        f"/c/{club.slug}/mail/reminders/",
        {"reminder_days": ["1", "5"]},
        follow=True,
    )
    assert response.status_code == 200
    assert b"Settings saved." in response.content
    page = client.get(f"/c/{club.slug}/mail/reminders/").content.decode()
    assert "max-width: 8rem" not in page


@pytest.mark.story("U986")
def test_settings_page_whats_new_only_change_says_settings_saved():
    from django.test import Client

    data = _make_club_and_members("27")
    club = data["club"]
    client = Client()
    client.force_login(data["admin_user"])
    response = client.post(
        f"/c/{club.slug}/mail/reminders/",
        {"reminder_days": ["1"], "whats_new_days": "3"},
        follow=True,
    )
    assert b"Settings saved." in response.content


@pytest.mark.story("U1460")
def test_cancel_notice_respects_notice_opt_out():
    """Cancel notice respects EmailPreference opt-out (like change notice)."""
    data = _make_club_and_members("17")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)
    _disable_reminder(member2_mem)  # Disable member2 reminders
    _disable_notice(member2_mem)  # Disable member2 notices too

    send_reminders()

    # Disable notice preference for member1
    _disable_notice(member1_mem)

    session.cancelled = True
    session.save()

    cancel_messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.CANCEL)
    # admin only (member1 opted out of notices, member2 opted out of both)
    assert cancel_messages.count() == 1
    assert cancel_messages.first().user == data["admin_user"]


def test_change_notice_uses_notice_preference():
    """Change notice uses notice preference (not reminder preference)."""
    data = _make_club_and_members("18")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)
    _disable_notice(member1_mem)  # Opted out of notices
    _disable_reminder(member2_mem)
    _disable_notice(member2_mem)

    send_reminders()

    from play_sessions.core import from_club_local

    target_date = timezone.now().date() + timedelta(days=3)
    naive_new = timezone.datetime(target_date.year, target_date.month, target_date.day, 20, 0, 0)
    new_start = from_club_local(club, naive_new)

    session.starts_at = new_start
    session.ends_at = new_start + timedelta(hours=3)
    session.save()

    change_messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.CHANGE)
    # admin gets the change notice (member1 opted out of notices, member2 opted out of reminders)
    assert change_messages.count() == 1
    assert change_messages.first().user == data["admin_user"]


def test_reminder_email_contains_session_details():
    """Reminder email includes title, date, time, GM name, location."""
    data = _make_club_and_members("19")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    _make_session(club, gm, days_from_now=3, title="My Adventure", location="The Tavern")
    _enable_reminder(member1_mem)
    _disable_reminder(member2_mem)

    send_reminders()

    message = EmailMessage.objects.get(kind=EmailMessage.Kind.REMINDER, user=data["member1_user"])
    payload = message.payload

    text = payload.text
    assert "My Adventure" in text
    assert "The Tavern" in text
    assert "days before" not in text


def test_cancel_email_contains_session_details():
    """Cancel email includes title, date, time, GM name, location."""
    data = _make_club_and_members("20")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3, title="Cancelled Quest", location="The Keep")
    _enable_reminder(member1_mem)
    _enable_notice(member1_mem)
    _disable_reminder(member2_mem)
    _disable_notice(member2_mem)

    send_reminders()
    session.cancelled = True
    session.save()

    message = EmailMessage.objects.get(kind=EmailMessage.Kind.CANCEL, user=data["member1_user"])
    payload = message.payload

    text = payload.text
    assert "Cancelled Quest" in text
    assert "The Keep" in text


def test_reminder_email_contains_no_game_master():
    """Reminder email does not contain game master references."""
    data = _make_club_and_members("22")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]

    _make_session(club, gm, days_from_now=3, title="My Adventure", location="The Tavern")
    _enable_reminder(member1_mem)

    send_reminders()

    message = EmailMessage.objects.get(kind=EmailMessage.Kind.REMINDER, user=data["member1_user"])
    payload = message.payload

    text = payload.text
    assert "Game master" not in text
    assert "game master" not in text
    assert "Game Master" not in text


def test_cancel_email_contains_no_game_master():
    """Cancel email does not contain game master references."""
    data = _make_club_and_members("23")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]

    session = _make_session(club, gm, days_from_now=3, title="Cancelled Quest", location="The Keep")
    _enable_reminder(member1_mem)
    _enable_notice(member1_mem)

    send_reminders()
    session.cancelled = True
    session.save()

    message = EmailMessage.objects.get(kind=EmailMessage.Kind.CANCEL, user=data["member1_user"])
    payload = message.payload

    text = payload.text
    assert "Game master" not in text
    assert "game master" not in text
    assert "Game Master" not in text


def test_change_email_contains_no_game_master():
    """Change email does not contain game master references."""
    data = _make_club_and_members("24")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]

    session = _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)
    _enable_notice(member1_mem)

    send_reminders()

    from play_sessions.core import from_club_local

    target_date = timezone.now().date() + timedelta(days=3)
    naive_new = timezone.datetime(target_date.year, target_date.month, target_date.day, 20, 0, 0)
    new_start = from_club_local(club, naive_new)

    session.starts_at = new_start
    session.ends_at = new_start + timedelta(hours=3)
    session.save()

    message = EmailMessage.objects.get(kind=EmailMessage.Kind.CHANGE, user=data["member1_user"])
    payload = message.payload

    text = payload.text
    assert "Game master" not in text
    assert "game master" not in text
    assert "Game Master" not in text


def test_change_email_contains_old_and_new_times():
    """Change email includes both old and new times."""
    data = _make_club_and_members("21")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)
    _enable_notice(member1_mem)
    _disable_reminder(member2_mem)
    _disable_notice(member2_mem)

    send_reminders()

    from play_sessions.core import from_club_local

    target_date = timezone.now().date() + timedelta(days=3)
    naive_new = timezone.datetime(target_date.year, target_date.month, target_date.day, 20, 0, 0)
    new_start = from_club_local(club, naive_new)

    session.starts_at = new_start
    session.ends_at = new_start + timedelta(hours=3)
    session.save()

    message = EmailMessage.objects.get(kind=EmailMessage.Kind.CHANGE, user=data["member1_user"])
    payload = message.payload

    text = payload.text
    assert "Start changed from" in text
    assert "Date: " in text


# --- Answer awareness tests ---


def test_reminder_respects_existing_yes_answer():
    """Member who answered Yes gets 'You answered: Yes' and only Maybe/No buttons."""
    data = _make_club_and_members("ya1")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3, title="D&D Night")
    _enable_reminder(member1_mem)
    _disable_reminder(member2_mem)  # Disable member2 to isolate test

    # Member already answered Yes
    PlayerRSVP.objects.create(
        session=session,
        member=member1_mem,
        answer=PlayerRSVP.Answer.YES,
        answered_by=data["member1_user"],
    )

    send_reminders()

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    assert messages.count() == 2  # admin + member1
    msg = messages.get(user=data["member1_user"])
    payload = msg.payload

    text = payload.text
    html = payload.html

    # Text shows answer and change options
    assert "You answered: Yes" in text
    assert "Change to Maybe" in text
    assert "Change to No" in text
    assert "Are you coming?" not in text
    assert "Yes:" not in text  # No longer offered as a fresh choice

    # HTML shows answer and change options
    assert "You answered: Yes" in html
    assert "Change to Maybe" in html
    assert "Change to No" in html
    assert "Are you coming?" not in html
    assert ">Yes<" not in html  # No longer offered as a fresh choice
    # Only one card
    assert html.count('<table role="presentation"') == 1


def test_reminder_respects_existing_maybe_answer():
    """Member who answered Maybe gets 'You answered: Maybe' and only Yes/No buttons."""
    data = _make_club_and_members("ya2")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3, title="D&D Night")
    _enable_reminder(member1_mem)
    _disable_reminder(member2_mem)

    # Member already answered Maybe
    PlayerRSVP.objects.create(
        session=session,
        member=member1_mem,
        answer=PlayerRSVP.Answer.MAYBE,
        answered_by=data["member1_user"],
    )

    send_reminders()

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    assert messages.count() == 2  # admin + member1
    msg = messages.get(user=data["member1_user"])
    payload = msg.payload

    text = payload.text
    html = payload.html

    # Text shows answer and change options
    assert "You answered: Maybe" in text
    assert "Change to Yes" in text
    assert "Change to No" in text
    assert "Are you coming?" not in text
    assert "Maybe:" not in text  # No longer offered as a fresh choice

    # HTML shows answer and change options
    assert "You answered: Maybe" in html
    assert "Change to Yes" in html
    assert "Change to No" in html
    assert "Are you coming?" not in html
    assert ">Maybe<" not in html  # No longer offered as a fresh choice
    # Only one card
    assert html.count('<table role="presentation"') == 1


def test_reminder_no_answer_shows_three_buttons():
    """Member with no answer sees three buttons: Yes, Maybe, No."""
    data = _make_club_and_members("ya3")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    _make_session(club, gm, days_from_now=3, title="D&D Night")
    _enable_reminder(member1_mem)
    _disable_reminder(member2_mem)

    # No PlayerRSVP exists

    send_reminders()

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    assert messages.count() == 2  # admin + member1
    msg = messages.get(user=data["member1_user"])
    payload = msg.payload

    text = payload.text
    html = payload.html

    # Text shows three options
    assert "Are you coming?" in text
    assert "Yes:" in text
    assert "Maybe:" in text
    assert "No:" in text
    assert "You answered:" not in text

    # HTML shows three buttons
    assert "Are you coming?" in html
    assert ">Yes<" in html
    assert ">Maybe<" in html
    assert ">No<" in html
    assert "You answered:" not in html
    # Only one card
    assert html.count('<table role="presentation"') == 1


def test_reminder_member_who_answered_no_gets_no_reminder():
    """Member who answered No is skipped (existing behavior)."""
    data = _make_club_and_members("ya4")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)
    _enable_reminder(member2_mem)

    # member2 answers No
    PlayerRSVP.objects.create(
        session=session,
        member=member2_mem,
        answer=PlayerRSVP.Answer.NO,
        answered_by=data["member2_user"],
    )

    send_reminders()

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    # admin + member1 (member2 skipped)
    assert messages.count() == 2
    user_emails = {msg.user.email for msg in messages}
    assert data["admin_user"].email in user_emails
    assert data["member1_user"].email in user_emails
    assert data["member2_user"].email not in user_emails


def test_reminder_answer_changes_reflected_on_rebuild():
    """Changing answer after first send reflects in next reminder (send time, no caching)."""
    data = _make_club_and_members("ya5")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3, title="D&D Night")
    _enable_reminder(member1_mem)
    _disable_reminder(member2_mem)

    # First: no answer
    send_reminders()
    qs = EmailMessage.objects.filter(
        kind=EmailMessage.Kind.REMINDER, user=data["member1_user"]
    ).order_by("created")
    msg1 = qs.first()
    assert "Are you coming?" in msg1.payload.text
    assert "You answered:" not in msg1.payload.text

    # Now answer Yes
    PlayerRSVP.objects.create(
        session=session,
        member=member1_mem,
        answer=PlayerRSVP.Answer.YES,
        answered_by=data["member1_user"],
    )
    # Clear NoticeSent to force resend
    from mail.models import NoticeSent

    NoticeSent.objects.all().delete()

    send_reminders()
    msg2 = qs.last()
    assert "You answered: Yes" in msg2.payload.text
    assert "Are you coming?" not in msg2.payload.text

    # Now change to Maybe
    PlayerRSVP.objects.filter(session=session, member=member1_mem).update(
        answer=PlayerRSVP.Answer.MAYBE
    )
    NoticeSent.objects.all().delete()

    send_reminders()
    msg3 = qs.last()
    assert "You answered: Maybe" in msg3.payload.text
    assert "Change to Yes" in msg3.payload.text
    assert "Change to No" in msg3.payload.text


def test_reminder_html_single_card():
    """HTML contains exactly one card (table) for RSVP."""
    data = _make_club_and_members("ya6")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)
    _disable_reminder(member2_mem)

    send_reminders()

    msg = EmailMessage.objects.get(kind=EmailMessage.Kind.REMINDER, user=data["member1_user"])
    html = msg.payload.html

    # Exactly one card marker (table)
    assert html.count('<table role="presentation"') == 1
    # The card div has border-radius: 6px and overflow: hidden
    assert html.count("border-radius: 6px; overflow: hidden;") == 1


def test_reminder_unsubscribe_after_rsvp_buttons():
    """Unsubscribe line appears after RSVP buttons in HTML and text."""
    data = _make_club_and_members("ya7")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)
    _disable_reminder(member2_mem)

    send_reminders()

    msg = EmailMessage.objects.get(kind=EmailMessage.Kind.REMINDER, user=data["member1_user"])
    text = msg.payload.text
    html = msg.payload.html

    # In text, RSVP buttons come before unsubscribe
    rsvp_idx = text.index("Are you coming?")
    unsub_idx = text.index("To stop receiving session reminders")
    assert rsvp_idx < unsub_idx

    # In HTML, RSVP card comes before unsubscribe link
    rsvp_idx = html.index("Are you coming?")
    unsub_idx = html.index("session reminders")
    assert rsvp_idx < unsub_idx


def test_reminder_no_html_entities_in_text():
    """Text output contains no HTML entities for & and apostrophe in club/session names."""
    club = Club.objects.create(
        name="Bob's & Co",
        slug="bobs-co",
        timezone="America/New_York",
    )
    from mail.models import ClubMailSettings

    ClubMailSettings.objects.create(club=club)
    admin_user = User.objects.create_user(
        email="admin@test.com", password="pass12345678", display_name="Admin"
    )
    Membership.objects.create(user=admin_user, club=club, is_club_admin=True)
    member_user = User.objects.create_user(
        email="member@test.com", password="pass12345678", display_name="Member"
    )
    member_membership = Membership.objects.create(user=member_user, club=club)

    PlaySession.objects.create(
        club=club,
        title="D&D Night",
        starts_at=timezone.now() + timedelta(days=3),
        ends_at=timezone.now() + timedelta(days=3, hours=3),
        location="Virtual",
    )

    from mail.models import EmailPreference

    EmailPreference.objects.create(
        membership=member_membership,
        kind=EmailPreference.Kind.REMINDER,
        enabled=True,
    )

    send_reminders()

    msg = EmailMessage.objects.get(kind=EmailMessage.Kind.REMINDER, user=member_user)
    text = msg.payload.text

    # No HTML entities in text
    assert "&amp;" not in text
    assert "&#x27;" not in text
    assert "&lt;" not in text
    assert "&gt;" not in text
    assert "&quot;" not in text
    # Actual characters present
    assert "Bob's & Co" in text
    assert "D&D Night" in text


def test_cancel_email_no_html_entities_in_text():
    """Cancel email text contains no HTML entities."""
    club = Club.objects.create(
        name="Bob's & Co",
        slug="bobs-co-cancel",
        timezone="America/New_York",
    )
    from mail.models import ClubMailSettings

    ClubMailSettings.objects.create(club=club)
    admin_user = User.objects.create_user(
        email="admin2@test.com", password="pass12345678", display_name="Admin"
    )
    Membership.objects.create(user=admin_user, club=club, is_club_admin=True)
    member_user = User.objects.create_user(
        email="member2@test.com", password="pass12345678", display_name="Member"
    )
    member_membership = Membership.objects.create(user=member_user, club=club)

    session = PlaySession.objects.create(
        club=club,
        title="D&D Night",
        starts_at=timezone.now() + timedelta(days=3),
        ends_at=timezone.now() + timedelta(days=3, hours=3),
        location="Virtual",
    )

    from mail.models import EmailPreference

    EmailPreference.objects.create(
        membership=member_membership,
        kind=EmailPreference.Kind.REMINDER,
        enabled=True,
    )
    EmailPreference.objects.create(
        membership=member_membership,
        kind=EmailPreference.Kind.NOTICE,
        enabled=True,
    )

    from mail.reminders import send_reminders

    send_reminders()
    session.cancelled = True
    session.save()

    from mail.models import EmailMessage

    msg = EmailMessage.objects.get(kind=EmailMessage.Kind.CANCEL, user=member_user)
    text = msg.payload.text

    assert "&amp;" not in text
    assert "&#x27;" not in text
    assert "&lt;" not in text
    assert "&gt;" not in text
    assert "&quot;" not in text
    assert "Bob's & Co" in text
    assert "D&D Night" in text


def test_changed_email_no_html_entities_in_text():
    """Changed email text contains no HTML entities."""
    club = Club.objects.create(
        name="Bob's & Co",
        slug="bobs-co-change",
        timezone="America/New_York",
    )
    from mail.models import ClubMailSettings

    ClubMailSettings.objects.create(club=club)
    admin_user = User.objects.create_user(
        email="admin3@test.com", password="pass12345678", display_name="Admin"
    )
    Membership.objects.create(user=admin_user, club=club, is_club_admin=True)
    member_user = User.objects.create_user(
        email="member3@test.com", password="pass12345678", display_name="Member"
    )
    member_membership = Membership.objects.create(user=member_user, club=club)

    session = PlaySession.objects.create(
        club=club,
        title="D&D Night",
        starts_at=timezone.now() + timedelta(days=3),
        ends_at=timezone.now() + timedelta(days=3, hours=3),
        location="Virtual",
    )

    from mail.models import EmailPreference

    EmailPreference.objects.create(
        membership=member_membership,
        kind=EmailPreference.Kind.REMINDER,
        enabled=True,
    )
    EmailPreference.objects.create(
        membership=member_membership,
        kind=EmailPreference.Kind.NOTICE,
        enabled=True,
    )

    from mail.reminders import send_reminders
    from play_sessions.core import from_club_local

    send_reminders()

    target_date = timezone.now().date() + timedelta(days=3)
    naive_new = timezone.datetime(target_date.year, target_date.month, target_date.day, 20, 0, 0)
    new_start = from_club_local(club, naive_new)
    session.starts_at = new_start
    session.ends_at = new_start + timedelta(hours=3)
    session.save()

    from mail.models import EmailMessage

    msg = EmailMessage.objects.get(kind=EmailMessage.Kind.CHANGE, user=member_user)
    text = msg.payload.text

    assert "&amp;" not in text
    assert "&#x27;" not in text
    assert "&lt;" not in text
    assert "&gt;" not in text
    assert "&quot;" not in text
    assert "Bob's & Co" in text
    assert "D&D Night" in text


def test_added_to_club_no_html_entities_in_text():
    """Added to club email text contains no HTML entities."""
    club = Club.objects.create(
        name="Bob's & Co",
        slug="bobs-co-added",
        timezone="America/New_York",
    )
    member_user = User.objects.create_user(
        email="member4@test.com", password="pass12345678", display_name="Member"
    )
    Membership.objects.create(user=member_user, club=club)

    from mail.builders import render_email

    offer = JoinRequest.objects.create(
        club=club,
        user=member_user,
        source=JoinRequest.Source.EMAIL,
        expires_at=timezone.now() + timedelta(days=14),
    )
    subject, text, html = render_email(
        "welcome",
        "added_to_club",
        {
            "club": club,
            "site_url": "http://testserver",
            "subject": "Welcome!",
            "inviter_name": "Ann",
            "offer": offer,
            "accept_url": "http://testserver/invitations/1/accept/",
            "join_as": "a player",
        },
        club,
    )

    assert "&amp;" not in text
    assert "&#x27;" not in text
    assert "&lt;" not in text
    assert "&gt;" not in text
    assert "&quot;" not in text
    assert "Bob's & Co" in text
    assert "invited you to join" in text
    assert "http://testserver/invitations/1/accept/" in text


def test_welcome_no_html_entities_in_text():
    """Welcome email text contains no HTML entities."""
    club = Club.objects.create(
        name="Bob's & Co",
        slug="bobs-co-welcome",
        timezone="America/New_York",
    )
    member_user = User.objects.create_user(
        email="member5@test.com", password="pass12345678", display_name="Member"
    )
    member_membership = Membership.objects.create(user=member_user, club=club)

    from mail.builders import render_email

    subject, text, html = render_email(
        "welcome",
        "welcome",
        {
            "club": club,
            "welcome_link": "http://testserver/welcome/token",
            "subject": "Welcome!",
            "membership": member_membership,
            "user": member_user,
        },
        club,
    )

    assert "&amp;" not in text
    assert "&#x27;" not in text
    assert "&lt;" not in text
    assert "&gt;" not in text
    assert "&quot;" not in text
    assert "Bob's & Co" in text


def test_test_email_no_html_entities_in_text():
    """Test email text contains no HTML entities."""
    club = Club.objects.create(
        name="Bob's & Co",
        slug="bobs-co-test",
        timezone="America/New_York",
    )
    User.objects.create_user(
        email="sender@test.com", password="pass12345678", display_name="Sender's Name"
    )

    from mail.builders import render_email

    subject, text, html = render_email(
        "test",
        "test",
        {
            "club_name": "Bob's & Co",
            "sender_name": "Sender's Name",
            "sender_email": "sender@test.com",
            "subject": "Test",
            "club": club,
        },
        club,
    )

    assert "&amp;" not in text
    assert "&#x27;" not in text
    assert "&lt;" not in text
    assert "&gt;" not in text
    assert "&quot;" not in text
    assert "Bob's & Co" in text
    assert "Sender's Name" in text


def test_end_time_on_same_line_in_text():
    """End time appears on same line as start time in reminder text."""
    data = _make_club_and_members("ya8")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    _make_session(club, gm, days_from_now=3, title="D&D Night")
    _enable_reminder(member1_mem)
    _disable_reminder(member2_mem)

    send_reminders()

    msg = EmailMessage.objects.get(kind=EmailMessage.Kind.REMINDER, user=data["member1_user"])
    text = msg.payload.text

    # Find the Date line
    lines = text.split("\n")
    date_lines = [line for line in lines if line.startswith("Date:")]
    assert len(date_lines) == 1
    date_line = date_lines[0]
    # Should contain both start and end time on one line
    assert "at" in date_line
    assert "-" in date_line
    assert "PM" in date_line or "AM" in date_line


def test_cancel_end_time_on_same_line_in_text():
    """End time appears on same line as start time in cancel text."""
    data = _make_club_and_members("ya9")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]

    session = _make_session(club, gm, days_from_now=3, title="D&D Night")
    _enable_reminder(member1_mem)
    _enable_notice(member1_mem)

    from mail.reminders import send_reminders

    send_reminders()
    session.cancelled = True
    session.save()

    from mail.models import EmailMessage

    msg = EmailMessage.objects.get(kind=EmailMessage.Kind.CANCEL, user=data["member1_user"])
    text = msg.payload.text

    lines = text.split("\n")
    date_lines = [line for line in lines if line.startswith("Date:")]
    assert len(date_lines) == 1
    date_line = date_lines[0]
    assert "at" in date_line
    assert "-" in date_line


def test_change_end_time_on_same_line_in_text():
    """End time appears on same line as new start time in change text."""
    data = _make_club_and_members("ya10")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]

    session = _make_session(club, gm, days_from_now=3, title="D&D Night")
    _enable_reminder(member1_mem)
    _enable_notice(member1_mem)

    from mail.reminders import send_reminders
    from play_sessions.core import from_club_local

    send_reminders()

    target_date = timezone.now().date() + timedelta(days=3)
    naive_new = timezone.datetime(target_date.year, target_date.month, target_date.day, 20, 0, 0)
    new_start = from_club_local(club, naive_new)
    session.starts_at = new_start
    session.ends_at = new_start + timedelta(hours=3)
    session.save()

    from mail.models import EmailMessage

    msg = EmailMessage.objects.get(kind=EmailMessage.Kind.CHANGE, user=data["member1_user"])
    text = msg.payload.text

    lines = text.split("\n")
    # The date line should have the end time on the same line
    new_date_lines = [line for line in lines if line.startswith("Date:")]
    assert len(new_date_lines) == 1
    new_date_line = new_date_lines[0]
    assert "at" in new_date_line
    assert "-" in new_date_line


@pytest.mark.story("U1460")
def test_cancel_notice_member_who_said_no_is_skipped():
    """Member who answered No is skipped for cancel notice."""
    data = _make_club_and_members("cn1")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)
    _enable_notice(member1_mem)
    _enable_notice(member2_mem)

    # member2 answers No
    PlayerRSVP.objects.create(
        session=session,
        member=member2_mem,
        answer=PlayerRSVP.Answer.NO,
        answered_by=data["member2_user"],
    )

    session.cancelled = True
    session.save()

    cancel_messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.CANCEL)
    # admin + member1 (member2 said No)
    assert cancel_messages.count() == 2
    user_emails = {msg.user.email for msg in cancel_messages}
    assert data["admin_user"].email in user_emails
    assert data["member1_user"].email in user_emails
    assert data["member2_user"].email not in user_emails


@pytest.mark.story("U1460")
def test_cancel_notice_maybe_gets_notice():
    """Member who answered Maybe still gets cancel notice."""
    data = _make_club_and_members("cn2")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)
    _enable_notice(member1_mem)
    _enable_notice(member2_mem)

    # member2 answers Maybe
    PlayerRSVP.objects.create(
        session=session,
        member=member2_mem,
        answer=PlayerRSVP.Answer.MAYBE,
        answered_by=data["member2_user"],
    )

    session.cancelled = True
    session.save()

    cancel_messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.CANCEL)
    # admin + member1 + member2 (Maybe still gets cancel)
    assert cancel_messages.count() == 3
    user_emails = {msg.user.email for msg in cancel_messages}
    assert data["admin_user"].email in user_emails
    assert data["member1_user"].email in user_emails
    assert data["member2_user"].email in user_emails


@pytest.mark.story("U1460")
def test_cancel_notice_unanswered_gets_notice():
    """Unanswered member gets cancel notice (days_from_now=10 so no reminder)."""
    data = _make_club_and_members("cn3")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=10)
    _enable_notice(member1_mem)
    _enable_notice(member2_mem)

    # No RSVP answers at all

    session.cancelled = True
    session.save()

    cancel_messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.CANCEL)
    # admin + member1 + member2 (unanswered still gets cancel)
    assert cancel_messages.count() == 3
    user_emails = {msg.user.email for msg in cancel_messages}
    assert data["admin_user"].email in user_emails
    assert data["member1_user"].email in user_emails
    assert data["member2_user"].email in user_emails


@pytest.mark.story("U1460")
def test_cancel_notice_deactivated_member_skipped():
    """Deactivated member is excluded from cancel notices."""
    data = _make_club_and_members("cn4")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3)
    _enable_notice(member1_mem)
    _enable_notice(member2_mem)

    # Deactivate member2
    member2_mem.deactivated_at = timezone.now()
    member2_mem.save()

    session.cancelled = True
    session.save()

    cancel_messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.CANCEL)
    # admin + member1 only (member2 deactivated)
    assert cancel_messages.count() == 2
    user_emails = {msg.user.email for msg in cancel_messages}
    assert data["admin_user"].email in user_emails
    assert data["member1_user"].email in user_emails
    assert data["member2_user"].email not in user_emails


def _unsubscribe_tokens(kind):
    """Return {email: token} for the queued emails of this kind, after checking text and HTML."""
    import re

    found = {}
    for msg in EmailMessage.objects.filter(kind=kind):
        pattern = r"https?://[^\s\"'<>]+/mail/unsubscribe/([^/\s\"'<>]+)/"
        in_text = re.search(pattern, msg.payload.text)
        in_html = re.search(pattern, msg.payload.html)
        assert in_text, "no absolute unsubscribe link in text"
        assert in_html, "no absolute unsubscribe link in HTML"
        assert in_text.group(1) == in_html.group(1)
        found[msg.user.email] = in_text.group(1)
    return found


def _notices_ready(suffix):
    data = _make_club_and_members(suffix)
    session = _make_session(data["club"], data["admin_membership"], days_from_now=3)
    for key in ("member1_membership", "member2_membership"):
        _enable_notice(data[key])
    return data, session


@pytest.mark.story("E8")
def test_cancel_email_holds_own_unsubscribe_link_that_turns_notices_off(client):
    data, session = _notices_ready("e8c")
    session.cancelled = True
    session.save()

    tokens = _unsubscribe_tokens(EmailMessage.Kind.CANCEL)
    email1 = data["member1_user"].email
    email2 = data["member2_user"].email
    assert tokens[email1] != tokens[email2]

    url = f"/mail/unsubscribe/{tokens[email1]}/"
    assert client.get(url).status_code == 200
    assert client.post(url).status_code == 200
    pref = EmailPreference.objects.get(
        membership=data["member1_membership"], kind=EmailPreference.Kind.NOTICE
    )
    assert pref.enabled is False
    other = EmailPreference.objects.get(
        membership=data["member2_membership"], kind=EmailPreference.Kind.NOTICE
    )
    assert other.enabled is True


@pytest.mark.story("E8")
def test_change_email_holds_own_unsubscribe_link_that_turns_notices_off(client):
    data, session = _notices_ready("e8m")
    session.starts_at = session.starts_at + timedelta(hours=2)
    session.ends_at = session.ends_at + timedelta(hours=2)
    session.save()

    tokens = _unsubscribe_tokens(EmailMessage.Kind.CHANGE)
    email1 = data["member1_user"].email
    email2 = data["member2_user"].email
    assert tokens[email1] != tokens[email2]

    url = f"/mail/unsubscribe/{tokens[email1]}/"
    assert client.get(url).status_code == 200
    assert client.post(url).status_code == 200
    pref = EmailPreference.objects.get(
        membership=data["member1_membership"], kind=EmailPreference.Kind.NOTICE
    )
    assert pref.enabled is False
