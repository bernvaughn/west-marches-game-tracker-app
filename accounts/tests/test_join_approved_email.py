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
