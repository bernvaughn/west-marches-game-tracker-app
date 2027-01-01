import pytest
from django.contrib.messages import get_messages
from django.test import override_settings
from django.urls import reverse

from accounts import invites
from accounts.models import JoinRequest, Membership, User
from accounts.tests.test_invites_service import fill_members, free_club
from mail.models import EmailMessage

pytestmark = [pytest.mark.django_db, pytest.mark.story("U586")]


def _asker(club, admin, email="asker@example.com", name="Ada Asker"):
    link = invites.create_link(club, created_by=admin, label="Flyer")
    user = User.objects.create_user(email, password="pw", display_name=name)
    return invites.request_to_join(link, user)


def _url(name, club, *args):
    return reverse(f"invites:{name}", args=[club.slug, *args])


def _approve(club, admin, login, jr):
    return login(admin).post(_url("approve", club, jr.pk), follow=True)


@override_settings(MAIL_ENABLED=True)
def test_approve_queues_one_email(club, club_admin, login):
    jr = _asker(club, club_admin)
    _approve(club, club_admin, login, jr)
    msg = EmailMessage.objects.get(kind="join_approved")
    assert msg.to_address == jr.user.email
    assert msg.user == jr.user
    assert msg.club == club
    assert msg.subject == f"You joined {club.name}"


@override_settings(MAIL_ENABLED=True)
def test_email_names_club_and_links_home(club, club_admin, login):
    jr = _asker(club, club_admin)
    _approve(club, club_admin, login, jr)
    msg = EmailMessage.objects.get(kind="join_approved")
    link = "http://testserver" + reverse("club_home", args=[club.slug])
    for body in (msg.payload.text, msg.payload.html):
        assert club.name in body
        assert link in body
    assert club_admin.email not in msg.payload.text


@override_settings(MAIL_ENABLED=True)
def test_decline_sends_nothing(club, club_admin, login):
    jr = _asker(club, club_admin)
    login(club_admin).post(_url("decline", club, jr.pk))
    assert not EmailMessage.objects.exists()


@override_settings(MAIL_ENABLED=True)
def test_approve_at_limit_sends_nothing(club, club_admin, login):
    free_club(club)
    fill_members(club, 10)
    jr = _asker(club, club_admin)
    _approve(club, club_admin, login, jr)
    assert not EmailMessage.objects.exists()


@override_settings(MAIL_ENABLED=False)
def test_email_off_still_approves_and_warns(club, club_admin, login):
    jr = _asker(club, club_admin)
    r = _approve(club, club_admin, login, jr)
    assert Membership.objects.filter(club=club, user=jr.user).exists()
    jr.refresh_from_db()
    assert jr.status == "approved"
    assert EmailMessage.objects.filter(kind="join_approved", status="failed").exists()
    assert any(m.level_tag == "warning" for m in get_messages(r.wsgi_request))


@override_settings(MAIL_ENABLED=True)
def test_queue_error_does_not_undo_approval(club, club_admin, login, monkeypatch):
    def boom(**kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr("accounts.join_confirm.queue_email", boom)
    jr = _asker(club, club_admin)
    r = login(club_admin).post(_url("approve", club, jr.pk))
    assert r.status_code == 302
    assert Membership.objects.filter(club=club, user=jr.user).exists()
    assert JoinRequest.objects.get(pk=jr.pk).status == "approved"


@override_settings(MAIL_ENABLED=True)
def test_demo_mode_refuses_quietly(club, club_admin, login, monkeypatch):
    monkeypatch.setattr("mail.service.demo_mode", lambda: True)
    jr = _asker(club, club_admin)
    r = _approve(club, club_admin, login, jr)
    assert Membership.objects.filter(club=club, user=jr.user).exists()
    assert not EmailMessage.objects.exists()
    assert not any(m.level_tag == "warning" for m in get_messages(r.wsgi_request))


@pytest.mark.story("U1367")
@override_settings(MAIL_ENABLED=True)
def test_admin_approval_says_admin_and_automatic_does_not(club, club_admin, login):
    jr = _asker(club, club_admin)
    _approve(club, club_admin, login, jr)
    msg = EmailMessage.objects.get(kind="join_approved")
    assert "A club admin approved" in msg.payload.text

    from accounts.join_confirm import email_approved

    class Req:
        def build_absolute_uri(self, path):
            return "http://testserver" + path

    jr.decided_by = None
    email_approved(Req(), jr)
    last = EmailMessage.objects.filter(kind="join_approved").latest("pk")
    assert "A club admin approved" not in last.payload.text
    assert f"You joined {club.name}" in last.payload.text


# --- Next session and one next step (U2459) ---


def _session(club, **kw):
    from datetime import timedelta

    from django.utils import timezone

    from play_sessions.models import PlaySession

    kw.setdefault("starts_at", timezone.now() + timedelta(days=3))
    return PlaySession.objects.create(club=club, title="Game night", **kw)


def _approved_payload(club, admin, login):
    jr = _asker(club, admin)
    _approve(club, admin, login, jr)
    assert EmailMessage.objects.filter(kind="join_approved").count() == 1
    return EmailMessage.objects.get(kind="join_approved").payload, jr


@pytest.mark.story("U2459")
@override_settings(MAIL_ENABLED=True)
def test_next_session_rows_and_answer_button(club, club_admin, login):
    s = _session(club, location="Town hall")
    payload, _ = _approved_payload(club, club_admin, login)
    url = "http://testserver" + reverse("play_sessions:session_detail", args=[club.slug, s.pk])
    for body in (payload.text, payload.html):
        assert "Town hall" in body
        assert "Say if you are coming" in body
        assert url in body
        assert "Make your first character" not in body
    assert "Date:" in payload.text and "Location:" in payload.text
    assert "Open the club:" in payload.text
    assert "Open the club:" in payload.html


@pytest.mark.story("U2459")
@override_settings(MAIL_ENABLED=True)
def test_session_without_place_has_no_location_row(club, club_admin, login):
    _session(club)
    payload, _ = _approved_payload(club, club_admin, login)
    assert "Location" not in payload.text
    assert "Location" not in payload.html
    assert "Date:" in payload.text


@pytest.mark.story("U2459")
@override_settings(MAIL_ENABLED=True)
def test_no_session_offers_first_character(club, club_admin, login):
    payload, _ = _approved_payload(club, club_admin, login)
    link = "http://testserver" + reverse("characters:guided", args=[club.slug])
    for body in (payload.text, payload.html):
        assert "Make your first character" in body
        assert link in body
        assert "Date" not in body
        assert "Say if you are coming" not in body


@pytest.mark.story("U2459")
@override_settings(MAIL_ENABLED=True)
def test_sessions_off_or_unusable_sessions_are_skipped(club, club_admin, login, club_features_off):
    from datetime import timedelta

    from django.utils import timezone

    _session(club, cancelled=True)
    _session(club, starts_at=timezone.now() - timedelta(days=1))
    club_features_off(club, "sessions")
    _session(club, location="Hidden")
    payload, _ = _approved_payload(club, club_admin, login)
    assert "Hidden" not in payload.text
    assert "Make your first character" in payload.text


@pytest.mark.story("U2459")
@override_settings(MAIL_ENABLED=True)
def test_member_with_character_and_no_session_keeps_open_club(club, club_admin, login):
    from player_characters.models import Character

    jr = _asker(club, club_admin)
    membership = Membership.objects.create(user=jr.user, club=club)
    Character.objects.create(club=club, owner=membership, name="Aria")
    from accounts.join_confirm import email_approved

    class Req:
        def build_absolute_uri(self, path):
            return "http://testserver" + path

    email_approved(Req(), jr)
    payload = EmailMessage.objects.get(kind="join_approved").payload
    assert "Open the club" in payload.html
    assert "Make your first character" not in payload.html
    assert payload.text.count("/c/") == 1
