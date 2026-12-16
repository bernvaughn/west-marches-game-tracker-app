import pytest
from django.urls import reverse

from accounts.models import Membership
from accounts.signals import (
    ADMIN_TEMPORARY,
    EMAIL_RESET,
    SELF_CHANGE,
    WELCOME,
    password_set,
)
from mail.tokens import issue

pytestmark = pytest.mark.django_db

STRONG = "Tr0ub4dor&3-horse-staple"


@pytest.fixture
def received():
    calls = []

    def receiver(sender, **kwargs):
        calls.append(kwargs)

    password_set.connect(receiver, weak=False)
    yield calls
    password_set.disconnect(receiver)


def _check(received, user, source, revoke):
    assert len(received) == 1
    call = received[0]
    assert call["user"].pk == user.pk
    assert call["source"] == source
    assert call["revoke_agents"] is revoke


@pytest.mark.story("U404")
def test_self_change_sends_signal(received, player, login, django_capture_on_commit_callbacks):
    client = login(player)
    with django_capture_on_commit_callbacks(execute=True):
        resp = client.post(
            reverse("password_change"),
            {"old_password": "pw", "new_password1": STRONG, "new_password2": STRONG},
        )
    assert resp.status_code == 302
    _check(received, player, SELF_CHANGE, False)


@pytest.mark.story("U404")
def test_self_change_wrong_old_password_sends_nothing(
    received, player, login, django_capture_on_commit_callbacks
):
    client = login(player)
    with django_capture_on_commit_callbacks(execute=True):
        client.post(
            reverse("password_change"),
            {"old_password": "bad", "new_password1": STRONG, "new_password2": STRONG},
        )
    assert received == []


@pytest.mark.story("U398")
def test_admin_temporary_sends_signal(
    received, club, club_admin, player, login, django_capture_on_commit_callbacks
):
    player.must_change_password = True
    player.save(update_fields=["must_change_password"])
    m = Membership.objects.get(user=player, club=club)
    url = reverse("accounts:reset_password", args=[club.slug, m.pk])
    client = login(club_admin)
    with django_capture_on_commit_callbacks(execute=True):
        assert client.get(url).status_code == 200
    assert received == []
    with django_capture_on_commit_callbacks(execute=True):
        assert client.post(url).status_code == 200
    _check(received, player, ADMIN_TEMPORARY, True)


@pytest.mark.story("U398")
def test_admin_email_reset_sends_no_signal(
    received, club, club_admin, player, login, django_capture_on_commit_callbacks
):
    m = Membership.objects.get(user=player, club=club)
    url = reverse("accounts:reset_password", args=[club.slug, m.pk])
    with django_capture_on_commit_callbacks(execute=True):
        assert login(club_admin).post(url).status_code == 200
    assert received == []


@pytest.mark.story("U404")
def test_email_reset_sends_signal(received, player, client, django_capture_on_commit_callbacks):
    token = issue("password_reset", player)
    with django_capture_on_commit_callbacks(execute=True):
        resp = client.post(f"/mail/reset/{token}/", {"password": STRONG, "confirm": STRONG})
    assert resp.status_code == 302
    _check(received, player, EMAIL_RESET, True)


@pytest.mark.story("U404")
def test_email_reset_failures_send_nothing(
    received, player, client, django_capture_on_commit_callbacks
):
    token = issue("password_reset", player)
    with django_capture_on_commit_callbacks(execute=True):
        client.post(f"/mail/reset/{token}/", {"password": STRONG, "confirm": "other"})
        client.post("/mail/reset/not-a-token/", {"password": STRONG, "confirm": STRONG})
    assert received == []


@pytest.mark.story("U406")
def test_welcome_sends_signal(received, club, player, client, django_capture_on_commit_callbacks):
    token = issue("welcome", player, club=club)
    with django_capture_on_commit_callbacks(execute=True):
        resp = client.post(f"/mail/welcome/{token}/", {"password": STRONG, "confirm": STRONG})
    assert resp.status_code == 302
    _check(received, player, WELCOME, True)


@pytest.mark.story("U406")
def test_welcome_failures_send_nothing(
    received, club, player, client, django_capture_on_commit_callbacks
):
    token = issue("welcome", player, club=club)
    with django_capture_on_commit_callbacks(execute=True):
        client.post(f"/mail/welcome/{token}/", {"password": STRONG, "confirm": "other"})
        client.post("/mail/welcome/not-a-token/", {"password": STRONG, "confirm": STRONG})
    assert received == []
