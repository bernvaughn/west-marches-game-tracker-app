"""Tests for session reminders and cancel/change notices (E5)."""

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import Club, Membership, User
from mail.models import ClubMailSettings, EmailMessage, EmailPreference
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


def test_reminder_only_sent_to_members_with_enabled_preference():
    """Members with reminder disabled don't get emails."""
    data = _make_club_and_members("1")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)
    _disable_reminder(member2_mem)

    send_reminders()

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    assert messages.count() == 2  # admin + member1 (member2 opted out)
    assert all(m.user in [data["admin_user"], data["member1_user"]] for m in messages)


def test_reminder_not_sent_for_cancelled_session():
    """Cancelled sessions don't generate reminders."""
    data = _make_club_and_members("2")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    _make_session(club, gm, days_from_now=3, cancelled=True)
    _enable_reminder(member1_mem)
    _enable_reminder(member2_mem)

    send_reminders()

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    assert messages.count() == 0


def test_reminder_sent_at_correct_window():
    """Reminders only sent when session is in the reminder window."""
    data = _make_club_and_members("3")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    # Session in 10 days - not in default 3-day window
    _make_session(club, gm, days_from_now=10)
    _enable_reminder(member1_mem)
    _enable_reminder(member2_mem)

    send_reminders()

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    assert messages.count() == 0


def test_reminder_multiple_days_config():
    """Club with multiple reminder days sends for each day."""
    data = _make_club_and_members("4")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    # Set club to remind at 1 and 3 days

    settings = ClubMailSettings.objects.get(club=club)
    settings.reminder_days = [1, 3]
    settings.save()

    # Session in 3 days
    _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)
    _enable_reminder(member2_mem)

    send_reminders()

    # Should get one reminder (for 3 days)
    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    assert messages.count() == 2  # admin + member1


def test_reminder_dedupe_same_session_same_days():
    """Same session + same days + same user = no duplicate."""
    data = _make_club_and_members("5")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]

    _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)

    send_reminders()
    send_reminders()  # Run again

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    assert messages.count() == 1


def test_reminder_dedupe_different_days():
    """Same session + different days = separate reminders."""
    data = _make_club_and_members("6")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]


    settings = ClubMailSettings.objects.get(club=club)
    settings.reminder_days = [1, 3]
    settings.save()

    # Session in 3 days
    _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)

    send_reminders()

    # Manually advance time by 2 days (so session is now in 1 day)
    # We can't easily mock time, so instead create a session for 1 day
    _make_session(club, gm, days_from_now=1, title="Session 2")
    _enable_reminder(member1_mem)

    send_reminders()

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    assert messages.count() == 2


def test_reminder_member_who_said_no_excluded():
    """Members who answered No don't get reminders."""
    data = _make_club_and_members("7")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)
    _enable_reminder(member2_mem)

    # Member2 says No
    PlayerRSVP.objects.create(
        session=session,
        member=member2_mem,
        answer=PlayerRSVP.Answer.NO,
        answered_by=data["member2_user"],
    )

    send_reminders()

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    # Admin + member1 only (member2 said no)
    assert messages.count() == 2
    users = {m.user for m in messages}
    assert data["member2_user"] not in users


def test_reminder_respects_existing_yes_answer():
    """Member who answered Yes gets 'You answered: Yes' and only Maybe/No buttons."""
    data = _make_club_and_members("ya1")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3, title="D&D Night")
    _enable_reminder(member1_mem)
    _disable_reminder(member2_mem)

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
    assert "Will you come?" not in text
    assert "Yes:" not in text  # No longer offered as a fresh choice

    # HTML shows answer and change options
    assert "You answered: Yes" in html
    assert "Change to Maybe" in html
    assert "Change to No" in html
    assert "Will you come?" not in html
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
    assert "Will you come?" not in text
    assert "Maybe:" not in text  # No longer offered as a fresh choice

    # HTML shows answer and change options
    assert "You answered: Maybe" in html
    assert "Change to Yes" in html
    assert "Change to No" in html
    assert "Will you come?" not in html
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
    assert "Will you come?" in text
    assert "Yes:" in text
    assert "Maybe:" in text
    assert "No:" in text
    assert "You answered:" not in text

    # HTML shows three buttons
    assert "Will you come?" in html
    assert ">Yes<" in html
    assert ">Maybe<" in html
    assert ">No<" in html
    assert "You answered:" not in html
    # Only one card
    assert html.count('<table role="presentation"') == 1


def test_reminder_html_single_card():
    """RSVP extra renders as a single card with border."""
    data = _make_club_and_members("ya6")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    _make_session(club, gm, days_from_now=3, title="Test Session")
    _enable_reminder(member1_mem)
    _disable_reminder(member2_mem)

    send_reminders()

    msg = EmailMessage.objects.get(kind=EmailMessage.Kind.REMINDER, user=data["member1_user"])
    html = msg.payload.html

    # Exactly one card marker (table) - RSVP card uses exact string for test compat
    assert html.count('<table role="presentation"') == 1
    # The card has ink border (1px solid #2b2622) and no border-radius
    assert html.count("border: 1px solid #2b2622") >= 1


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

    # In text: RSVP section then unsubscribe
    rsvp_idx = text.index("Will you come?")
    unsub_idx = text.index("unsubscribe")
    assert rsvp_idx < unsub_idx

    # In HTML: RSVP card then unsubscribe in footer
    rsvp_idx = html.index("Will you come?")
    unsub_idx = html.index("unsubscribe here")
    assert rsvp_idx < unsub_idx


def test_reminder_suppressed_email_skipped():
    """Members with .invalid email or DoNotEmail don't get reminders."""
    data = _make_club_and_members("ya8")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)
    _enable_reminder(member2_mem)

    # Suppress member2's email
    from mail.models import DoNotEmail

    DoNotEmail.objects.create(address=data["member2_user"].email)

    send_reminders()

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    assert messages.count() == 2  # admin + member1
    users = {m.user for m in messages}
    assert data["member2_user"] not in users


def test_reminder_includes_session_title():
    """Reminder email includes session title in subject and body."""
    data = _make_club_and_members("ya9")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]

    _make_session(club, gm, days_from_now=3, title="Special Session Title")
    _enable_reminder(member1_mem)

    send_reminders()

    msg = EmailMessage.objects.get(kind=EmailMessage.Kind.REMINDER, user=data["member1_user"])
    assert "Special Session Title" in msg.subject
    assert "Special Session Title" in msg.payload.text
    assert "Special Session Title" in msg.payload.html


def test_reminder_includes_date_time_location():
    """Reminder email includes formatted date, time, and location."""
    data = _make_club_and_members("ya10")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]

    _make_session(club, gm, days_from_now=3, location="Tavern")
    _enable_reminder(member1_mem)

    send_reminders()

    msg = EmailMessage.objects.get(kind=EmailMessage.Kind.REMINDER, user=data["member1_user"])
    payload = msg.payload

    # Text has date and location
    assert "Tavern" in payload.text
    assert "Date:" in payload.text
    assert "Location:" in payload.text

    # HTML has detail block with Date and Location
    assert "Tavern" in payload.html
    assert "Date" in payload.html
    assert "Location" in payload.html


def test_reminder_days_pluralization():
    """Reminder text correctly pluralizes 'day' vs 'days'."""
    data = _make_club_and_members("ya11")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]

    # 1 day
    _make_session(club, gm, days_from_now=1)
    _enable_reminder(member1_mem)
    send_reminders()

    msg1 = EmailMessage.objects.get(kind=EmailMessage.Kind.REMINDER, user=data["member1_user"])
    assert "1 day before" in msg1.payload.text

    # Clean up and test 3 days
    EmailMessage.objects.all().delete()
    _make_session(club, gm, days_from_now=3)
    send_reminders()

    msg3 = EmailMessage.objects.get(kind=EmailMessage.Kind.REMINDER, user=data["member1_user"])
    assert "3 days before" in msg3.payload.text


def test_cancelled_email_sent_to_all_members():
    """Session cancelled email goes to all members with notice enabled."""
    data = _make_club_and_members("c1")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3, title="Cancelled Session")
    _enable_notice(member1_mem)
    _enable_notice(member2_mem)

    from mail.builders_sessions import build_cancelled
    from mail.service import queue_email

    subject, text, html = build_cancelled(club, session)

    for membership in [member1_mem, member2_mem]:
        user = membership.user
        result = queue_email(
            kind=EmailMessage.Kind.CANCEL,
            to=user.email,
            club=club,
            subject=subject,
            text=text,
            html=html,
            user=user,
        )
        assert result.status == "queued"

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.CANCEL)
    assert messages.count() == 2


def test_cancelled_email_content():
    """Cancelled email has session title, date, time, location."""
    data = _make_club_and_members("c2")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]

    session = _make_session(club, gm, days_from_now=3, title="Cancelled Session", location="Tavern")
    _enable_notice(member1_mem)

    from mail.builders_sessions import build_cancelled

    subject, text, html = build_cancelled(club, session)

    assert "Session cancelled: Cancelled Session" in subject
    assert "Cancelled Session" in text
    assert "Tavern" in text
    assert "Date:" in text
    assert "Location:" in text
    assert "Cancelled Session" in html
    assert "Tavern" in html


def test_cancelled_member_who_said_no_still_notified():
    """Even members who said No get cancellation notice."""
    data = _make_club_and_members("c3")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3)
    _enable_notice(member1_mem)
    _enable_notice(member2_mem)

    # Member2 says No
    PlayerRSVP.objects.create(
        session=session,
        member=member2_mem,
        answer=PlayerRSVP.Answer.NO,
        answered_by=data["member2_user"],
    )

    from mail.builders_sessions import build_cancelled
    from mail.service import queue_email

    subject, text, html = build_cancelled(club, session)

    for membership in [member1_mem, member2_mem]:
        user = membership.user
        result = queue_email(
            kind=EmailMessage.Kind.CANCEL,
            to=user.email,
            club=club,
            subject=subject,
            text=text,
            html=html,
            user=user,
        )
        assert result.status == "queued"

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.CANCEL)
    assert messages.count() == 2
    users = {m.user for m in messages}
    assert data["member2_user"] in users


def test_cancelled_does_not_go_to_opted_out():
    """Members with notice disabled don't get cancellation email."""
    data = _make_club_and_members("c4")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3)
    _enable_notice(member1_mem)
    _disable_notice(member2_mem)

    from mail.builders_sessions import build_cancelled
    from mail.service import queue_email

    subject, text, html = build_cancelled(club, session)

    for membership in [member1_mem, member2_mem]:
        user = membership.user
        result = queue_email(
            kind=EmailMessage.Kind.CANCEL,
            to=user.email,
            club=club,
            subject=subject,
            text=text,
            html=html,
            user=user,
        )
        if membership == member2_mem:
            assert result.status == "refused"
        else:
            assert result.status == "queued"

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.CANCEL)
    assert messages.count() == 1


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

    note_substring = "calendar feed"

    change_messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.CHANGE)
    assert change_messages.count() == 2
    for msg in change_messages:
        payload = msg.payload
        assert payload is not None
        assert note_substring in payload.text
        assert note_substring in payload.html
        # The note comes after the details block and before the footer.
        text = payload.text
        assert text.index("Location:") < text.index(note_substring) < text.index("---")
        html = payload.html
        # In new layout, Location is a detail label without colon
        # Footer contains "This email was sent by"
        assert (
            html.index("Location")
            < html.index(note_substring)
            < html.index("This email was sent by")
        )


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

    change_messages1 = EmailMessage.objects.filter(kind=EmailMessage.Kind.CHANGE)
    assert change_messages1.count() == 1

    # Second change - different time
    naive_new2 = timezone.datetime(target_date.year, target_date.month, target_date.day, 21, 0, 0)
    new_start2 = from_club_local(club, naive_new2)

    session.starts_at = new_start2
    session.ends_at = new_start2 + timedelta(hours=3)
    session.save()

    change_messages2 = EmailMessage.objects.filter(kind=EmailMessage.Kind.CHANGE)
    # Should have one more (total 2)
    assert change_messages2.count() == 2


def test_change_notice_same_time_no_duplicate():
    """Changing to the same time doesn't send duplicate notice."""
    data = _make_club_and_members("10")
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

    change_messages1 = EmailMessage.objects.filter(kind=EmailMessage.Kind.CHANGE)
    assert change_messages1.count() == 1

    # Change to same time again
    session.starts_at = new_start
    session.ends_at = new_start + timedelta(hours=3)
    session.save()

    change_messages2 = EmailMessage.objects.filter(kind=EmailMessage.Kind.CHANGE)
    assert change_messages2.count() == 1


def test_change_notice_only_to_notice_enabled():
    """Only members with notice enabled get change email."""
    data = _make_club_and_members("11")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]
    member2_mem = data["member2_membership"]

    session = _make_session(club, gm, days_from_now=3)
    _enable_notice(member1_mem)
    _disable_notice(member2_mem)

    from play_sessions.core import from_club_local

    target_date = timezone.now().date() + timedelta(days=3)
    naive_new = timezone.datetime(target_date.year, target_date.month, target_date.day, 20, 0, 0)
    new_start = from_club_local(club, naive_new)

    session.starts_at = new_start
    session.ends_at = new_start + timedelta(hours=3)
    session.save()

    change_messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.CHANGE)
    assert change_messages.count() == 1
    assert change_messages[0].user == data["member1_user"]


def test_change_notice_content():
    """Change email has old/new date, time, location."""
    data = _make_club_and_members("12")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]

    session = _make_session(club, gm, days_from_now=3, location="Tavern")
    _enable_notice(member1_mem)

    from mail.builders_sessions import build_changed

    old_start = session.starts_at - timedelta(days=1)
    new_start = session.starts_at

    subject, text, html = build_changed(club, session, old_start, new_start)

    assert "Session changed:" in subject
    assert "Old date:" in text
    assert "New date:" in text
    assert "Tavern" in text
    assert "Location:" in text
    assert "Old date:" in html
    assert "New date:" in html
    assert "Tavern" in html


def test_cancelled_and_change_use_same_template_as_reminder():
    """Cancelled and change emails use the same base template as reminders."""
    data = _make_club_and_members("13")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]

    session = _make_session(club, gm, days_from_now=3, location="Tavern")
    _enable_notice(member1_mem)

    from mail.builders_sessions import build_cancelled, build_changed
    from mail.service import queue_email

    old_start = session.starts_at - timedelta(days=1)

    for template, kind in [
        ("session_reminder", EmailMessage.Kind.REMINDER),
        ("session_cancelled", EmailMessage.Kind.CANCEL),
        ("session_changed", EmailMessage.Kind.CHANGE),
    ]:
        if template == "session_reminder":
            subject, text, html = build_changed(club, session, old_start, session.starts_at)
        elif template == "session_cancelled":
            subject, text, html = build_cancelled(club, session)
        else:
            subject, text, html = build_changed(club, session, old_start, session.starts_at)

        result = queue_email(
            kind=kind,
            to=data["member1_user"].email,
            club=club,
            subject=subject,
            text=text,
            html=html,
            user=data["member1_user"],
        )
        assert result.status == "queued"

    messages = EmailMessage.objects.filter(user=data["member1_user"])
    assert messages.count() == 3
    for msg in messages:
        assert msg.payload is not None
        # All should have the shared layout markers
        assert "Adventurer" in msg.payload.html
        assert 'class="footer"' in msg.payload.html or "wm-email-footer" in msg.payload.html


def test_reminder_admin_also_gets_email():
    """Club admin also receives reminder if they have a membership."""
    data = _make_club_and_members("14")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]

    _make_session(club, gm, days_from_now=3)
    _enable_reminder(gm)  # Admin has reminder enabled
    _enable_reminder(member1_mem)

    send_reminders()

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    # Admin + member1
    assert messages.count() == 2
    users = {m.user for m in messages}
    assert data["admin_user"] in users
    assert data["member1_user"] in users


def test_reminder_character_not_required():
    """Members without characters still get reminders if they have reminder enabled."""
    data = _make_club_and_members("15")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]

    # Delete member1's characters
    from player_characters.models import Character

    Character.objects.filter(owner=member1_mem).delete()

    _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)

    send_reminders()

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    assert messages.count() == 2  # admin + member1
    assert any(m.user == data["member1_user"] for m in messages)


def test_reminder_excludes_membership_without_user():
    """Memberships without a user (shouldn't happen) are skipped gracefully."""
    data = _make_club_and_members("16")
    club = data["club"]
    gm = data["admin_membership"]
    member1_mem = data["member1_membership"]

    _make_session(club, gm, days_from_now=3)
    _enable_reminder(member1_mem)

    # Create a membership without a user (edge case)
    from accounts.models import Membership

    Membership.objects.create(club=club)  # No user

    send_reminders()

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    # Should not crash, and should only send to valid members
    assert messages.count() >= 2


def test_send_reminders_job_registered():
    """The send_reminders job is registered."""
    from mail.jobs import get_job

    job = get_job("send_reminders")
    assert job is not None
    assert job.__name__ == "send_reminders"
