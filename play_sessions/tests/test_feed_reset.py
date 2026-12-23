"""U482: resetting the calendar link warns the admin and can email members."""

import pytest
from django.urls import reverse

from accounts.models import Membership, User
from mail.models import DoNotEmail, EmailMessage, EmailPayload, EmailPreference
from play_sessions.feed import get_or_create_token
from play_sessions.feed_notice import notice_unavailable_reason

pytestmark = [pytest.mark.django_db, pytest.mark.story("U482")]

KIND = EmailMessage.Kind.CALENDAR_RESET


@pytest.fixture(autouse=True)
def mail_on(settings):
    settings.MAIL_ENABLED = True
    settings.DEMO_MODE = False


def _urls(club):
    return (
        reverse("play_sessions:feed_reset_confirm", args=[club.slug]),
        reverse("play_sessions:feed_reset", args=[club.slug]),
    )


def _notices():
    return EmailMessage.objects.filter(kind=KIND)


def _reset(client, club, callbacks, **data):
    with callbacks(execute=True):
        return client.post(_urls(club)[1], data, follow=True)


def _text(response):
    return " ".join(str(m) for m in response.context["messages"])


def test_confirm_page_warns_and_ticks_box(client, club, club_admin):
    client.force_login(club_admin)
    html = client.get(_urls(club)[0]).content.decode()
    assert "unsubscribed from the club calendar" in html
    assert "subscribe again" in html
    assert "Deactivate that person first" in html
    assert "feed token" not in html.lower()
    assert 'name="notify_members" id="id_notify_members" checked' in html


def test_calendar_page_uses_plain_wording(client, club, club_admin):
    client.force_login(club_admin)
    html = client.get(reverse("play_sessions:calendar", args=[club.slug])).content.decode()
    assert "Reset calendar link" in html
    assert _urls(club)[0] in html
    assert "feed token" not in html.lower()


def test_confirm_page_admin_only(client, club, player, game_master):
    for user in (player, game_master):
        client.force_login(user)
        assert client.get(_urls(club)[0]).status_code == 403


def test_ticked_queues_one_email_per_member(
    client, club, club_admin, player, django_capture_on_commit_callbacks
):
    client.force_login(club_admin)
    old = get_or_create_token(club)
    response = _reset(client, club, django_capture_on_commit_callbacks, notify_members="on")
    assert get_or_create_token(club) != old
    sent = list(_notices())
    assert sorted(m.to_address for m in sent) == ["admin@example.com", "player@example.com"]
    assert "2 emails queued" in _text(response)


def test_unticked_resets_and_sends_nothing(
    client, club, club_admin, player, django_capture_on_commit_callbacks
):
    client.force_login(club_admin)
    old = get_or_create_token(club)
    response = _reset(client, club, django_capture_on_commit_callbacks)
    assert get_or_create_token(club) != old
    assert not _notices().exists()
    assert "Nobody was notified" in _text(response)


def test_only_current_active_unsuppressed_members(
    client, club, other_club, club_admin, player, other_player, django_capture_on_commit_callbacks
):
    gone = User.objects.create_user("gone@example.com", password="pw")
    Membership.objects.create(user=gone, club=club, deactivated_at="2026-01-01T00:00:00Z")
    off = User.objects.create_user("off@example.com", password="pw", is_active=False)
    Membership.objects.create(user=off, club=club)
    muted = User.objects.create_user("muted@example.com", password="pw")
    Membership.objects.create(user=muted, club=club)
    DoNotEmail.objects.create(address="muted@example.com")
    elsewhere = User.objects.create_user("else@example.com", password="pw")
    Membership.objects.create(user=elsewhere, club=other_club)
    client.force_login(club_admin)
    _reset(client, club, django_capture_on_commit_callbacks, notify_members="on")
    assert sorted(m.to_address for m in _notices()) == [
        "admin@example.com",
        "other@example.com",
        "player@example.com",
    ]


def test_ignores_email_preferences(
    client, club, club_admin, player, django_capture_on_commit_callbacks
):
    membership = Membership.objects.get(user=player, club=club)
    for kind in EmailPreference.Kind.values:
        EmailPreference.objects.create(membership=membership, kind=kind, enabled=False)
    client.force_login(club_admin)
    _reset(client, club, django_capture_on_commit_callbacks, notify_members="on")
    assert _notices().filter(to_address="player@example.com").count() == 1


def test_email_holds_no_token_or_feed_url(
    client, club, club_admin, django_capture_on_commit_callbacks
):
    client.force_login(club_admin)
    old = get_or_create_token(club)
    _reset(client, club, django_capture_on_commit_callbacks, notify_members="on")
    new = get_or_create_token(club)
    payload = EmailPayload.objects.get(message__kind=KIND)
    for body in (payload.text, payload.html):
        assert old not in body
        assert new not in body
        assert "/sessions/feed/" not in body
        assert f"/c/{club.slug}/sessions/" in body


@pytest.mark.parametrize("mode", ["mail_off", "demo"])
def test_email_unavailable(
    mode, client, club, club_admin, settings, monkeypatch, django_capture_on_commit_callbacks
):
    if mode == "demo":
        # The demo middleware blocks plain test clients, so switch the mail checks only.
        monkeypatch.setattr("play_sessions.feed_notice.demo_mode", lambda: True)
        monkeypatch.setattr("mail.service.demo_mode", lambda: True)
    else:
        settings.MAIL_ENABLED = False
    assert notice_unavailable_reason()
    client.force_login(club_admin)
    html = client.get(_urls(club)[0]).content.decode()
    assert "disabled" in html
    assert "checked" not in html.split('id="id_notify_members"')[1].split(">")[0]
    assert "Nobody will be notified" in html
    old = get_or_create_token(club)
    response = _reset(client, club, django_capture_on_commit_callbacks, notify_members="on")
    assert get_or_create_token(club) != old
    assert not EmailMessage.objects.exists()
    assert "Nobody was notified" in _text(response)


def test_reset_is_post_only_and_admin_only(
    client, club, club_admin, player, django_capture_on_commit_callbacks
):
    reset = _urls(club)[1]
    client.force_login(club_admin)
    assert client.get(reset).status_code == 405
    client.force_login(player)
    with django_capture_on_commit_callbacks(execute=True):
        assert client.post(reset, {"notify_members": "on"}).status_code == 403
    assert not _notices().exists()


def test_send_log_lists_each_message(
    client, club, club_admin, player, django_capture_on_commit_callbacks
):
    client.force_login(club_admin)
    _reset(client, club, django_capture_on_commit_callbacks, notify_members="on")
    html = client.get(reverse("mail:log", args=[club.slug])).content.decode()
    assert "player@example.com" in html
    assert "admin@example.com" in html
    assert "Calendar link reset" in html


# --- U1021: daily limit on the email to every member ---

NOON = 1_800_000_000 - (1_800_000_000 % 86400) + 12 * 3600


@pytest.fixture
def pinned_cache(monkeypatch):
    import time
    import uuid

    from django.core.cache import cache
    from django.test import override_settings

    caches = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": uuid.uuid4().hex,
        }
    }
    clock = {"now": float(NOON)}
    monkeypatch.setattr(time, "time", lambda: clock["now"])
    with override_settings(CACHES=caches):
        cache.clear()
        yield clock


@pytest.mark.story("U1021")
def test_fourth_reset_in_a_day_resets_but_sends_no_email(
    client, club, club_admin, player, django_capture_on_commit_callbacks, pinned_cache
):
    client.force_login(club_admin)
    for _ in range(3):
        _reset(client, club, django_capture_on_commit_callbacks, notify_members="on")
    sent = _notices().count()
    assert sent > 0
    token = get_or_create_token(club)

    response = _reset(client, club, django_capture_on_commit_callbacks, notify_members="on")

    assert get_or_create_token(club) != token
    assert _notices().count() == sent
    assert "No email was sent" in _text(response)
    assert "3 of these emails a day" in _text(response)


@pytest.mark.story("U1021")
def test_reset_limit_is_per_club_and_starts_again_next_day(
    client, club, other_club, club_admin, django_capture_on_commit_callbacks, pinned_cache
):
    other_admin = User.objects.create_user("oa@example.com", password="pw", display_name="OA")
    Membership.objects.create(user=other_admin, club=other_club, is_club_admin=True)
    Membership.objects.create(
        user=User.objects.create_user("om@example.com", password="pw", display_name="OM"),
        club=other_club,
    )
    client.force_login(club_admin)
    for _ in range(4):
        _reset(client, club, django_capture_on_commit_callbacks, notify_members="on")
    before = _notices().count()

    client.force_login(other_admin)
    other = _reset(client, other_club, django_capture_on_commit_callbacks, notify_members="on")
    assert "No email was sent" not in _text(other)
    assert _notices().count() > before

    pinned_cache["now"] += 86400
    client.force_login(club_admin)
    again = _reset(client, club, django_capture_on_commit_callbacks, notify_members="on")
    assert "No email was sent" not in _text(again)
