"""Verify the newsletter reminder job and its queued email."""

from datetime import UTC, datetime, timedelta
from io import StringIO

import pytest
from django.core.management import call_command
from django.urls import reverse

from accounts.models import Club, Membership, User
from mail.jobs import registered_jobs
from mail.models import DoNotEmail, EmailMessage, EmailPreference, JobRun, NoticeSent
from newsletter.models import NewsletterIssue
from play_sessions.models import PlaySession

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 12, 13, 18, tzinfo=UTC)

# Capture startup registration before mail command tests can clear the registry.
STARTUP_JOBS = dict(registered_jobs())


@pytest.fixture
def reminder_job():
    from newsletter.reminders import send_newsletter_reminders

    return send_newsletter_reminders


@pytest.fixture(autouse=True)
def reminder_settings(settings, monkeypatch, set_release_cutoff):
    settings.MAIL_ENABLED = True
    settings.SITE_URL = "https://clubs.example.com/"
    monkeypatch.setattr("newsletter.reminders.timezone.now", lambda: NOW)
    set_release_cutoff(NOW - timedelta(days=20))


def make_session(club, days=2, *, has_end=True, cancelled=False):
    effective_end = NOW - timedelta(days=days)
    return PlaySession.objects.create(
        club=club,
        title="The Lost Library",
        starts_at=effective_end - timedelta(hours=3) if has_end else effective_end,
        ends_at=effective_end if has_end else None,
        cancelled=cancelled,
    )


def add_member(club, name, *, is_superuser=False, **roles):
    user = User.objects.create_user(email=f"{name}@example.com", is_superuser=is_superuser)
    return Membership.objects.create(club=club, user=user, **roles)


@pytest.mark.story("U309")
def test_day_two_queues_one_email_per_manager(nl_club, nl_gm, nl_member, reminder_job):
    session = make_session(nl_club)
    gm = add_member(nl_club, "gm-only", is_game_master=True)
    admin = add_member(nl_club, "admin", is_club_admin=True)
    site_admin = add_member(nl_club, "site-admin", is_superuser=True)
    other_club = Club.objects.create(name="Other Club", slug="other")
    add_member(other_club, "other-gm", is_game_master=True)
    EmailPreference.objects.create(
        membership=gm, kind=EmailPreference.Kind.NEWSLETTER, enabled=False
    )
    EmailPreference.objects.create(membership=gm, kind=EmailPreference.Kind.REMINDER, enabled=False)

    assert reminder_job() == 4
    assert reminder_job() == 0

    expected_users = {gm.user_id, admin.user_id, nl_gm.user_id, site_admin.user_id}
    assert set(NoticeSent.objects.values_list("kind", "key", "user_id")) == {
        (NoticeSent.Kind.NEWSLETTER_REMINDER, str(session.pk), user_id)
        for user_id in expected_users
    }
    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.NEWSLETTER_REMINDER)
    assert messages.count() == 4
    assert set(messages.values_list("user_id", flat=True)) == expected_users
    editor_path = reverse(
        "newsletter:post_edit", kwargs={"club_slug": nl_club.slug, "session_pk": session.pk}
    )
    editor_url = f"https://clubs.example.com{editor_path}"
    for message in messages:
        assert message.status == EmailMessage.Status.QUEUED
        assert session.title in message.subject
        assert session.title in message.payload.text
        assert session.title in message.payload.html
        assert editor_url in message.payload.text
        assert f'href="{editor_url}"' in message.payload.html
    assert not NewsletterIssue.objects.exists()


@pytest.mark.story("U309")
@pytest.mark.parametrize(
    ("days", "has_end", "cancelled", "expected"),
    [
        (1, True, False, 0),
        (2, False, False, 1),
        (14, True, False, 1),
        (15, True, False, 0),
        (2, True, True, 0),
    ],
)
def test_session_window(nl_club, nl_gm, days, has_end, cancelled, expected, reminder_job):
    make_session(nl_club, days, has_end=has_end, cancelled=cancelled)
    assert reminder_job() == expected
    assert EmailMessage.objects.count() == expected


@pytest.mark.story("U309")
@pytest.mark.parametrize(("published_post", "expected"), [(False, 1), (True, 0)])
def test_only_published_post_issue_prevents_reminder(
    nl_club, nl_gm, published_post, expected, reminder_job
):
    session = make_session(nl_club)
    for kind in NewsletterIssue.Kind:
        published = kind == NewsletterIssue.Kind.PRE or published_post
        NewsletterIssue.objects.create(
            club=nl_club,
            session=session,
            kind=kind,
            status=NewsletterIssue.Status.PUBLISHED if published else NewsletterIssue.Status.DRAFT,
            published_at=NOW - timedelta(days=1) if published else None,
        )

    assert reminder_job() == expected
    assert EmailMessage.objects.count() == expected


@pytest.mark.story("U311")
@pytest.mark.parametrize("days", [3, 4])
def test_release_cutoff_excludes_sessions_at_or_before_it(
    nl_club, nl_gm, set_release_cutoff, days, reminder_job
):
    set_release_cutoff(NOW - timedelta(days=3))
    make_session(nl_club, days)

    assert reminder_job() == 0
    assert not EmailMessage.objects.exists()
    assert not NoticeSent.objects.exists()


@pytest.mark.story("U309")
@pytest.mark.parametrize("feature", ["sessions", "newsletter"])
def test_either_feature_switch_stops_reminders(nl_club, nl_gm, feature, reminder_job):
    make_session(nl_club)
    nl_club.disabled_features = [feature]
    nl_club.save(update_fields=["disabled_features"])

    assert reminder_job() == 0
    assert not EmailMessage.objects.exists()
    assert not NoticeSent.objects.exists()


@pytest.mark.story("U309")
def test_suppressed_recipient_can_be_retried(nl_club, nl_gm, reminder_job):
    make_session(nl_club)
    suppression = DoNotEmail.objects.create(address=nl_gm.user.email)

    assert reminder_job() == 0
    assert not EmailMessage.objects.exists()
    assert not NoticeSent.objects.exists()

    suppression.delete()
    assert reminder_job() == 1
    assert NoticeSent.objects.count() == 1


@pytest.mark.story("U309")
def test_run_mail_jobs_queues_reminder(nl_club, nl_gm, monkeypatch):
    job = STARTUP_JOBS["send_newsletter_reminders"]
    monkeypatch.setattr("mail.jobs._jobs", {"send_newsletter_reminders": job})
    make_session(nl_club)

    call_command("run_mail_jobs", stdout=StringIO())

    assert JobRun.objects.get(name="send_newsletter_reminders").ok
    assert EmailMessage.objects.get().kind == EmailMessage.Kind.NEWSLETTER_REMINDER


@pytest.mark.story("U385")
def test_archived_club_gets_no_newsletter_reminder(nl_club, nl_gm, reminder_job):
    make_session(nl_club)
    nl_club.archived_at = NOW
    nl_club.save(update_fields=["archived_at"])

    assert reminder_job() == 0
    assert not EmailMessage.objects.exists()
