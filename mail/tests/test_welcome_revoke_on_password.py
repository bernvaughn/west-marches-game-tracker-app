import pytest
from django.urls import reverse

from accounts.models import Membership
from mail.tokens import issue, peek

pytestmark = pytest.mark.django_db

STRONG = "Tr0ub4dor&3-horse-staple"


def _assert_dead(client, token):
    assert peek(token, "welcome") is None
    resp = client.get(f"/mail/welcome/{token}/")
    assert resp.context["valid"] is False
    assert "invalid or has expired" in resp.content.decode()


@pytest.mark.story("U406")
def test_self_change_ends_welcome_links(
    club, other_club, player, login, client, django_capture_on_commit_callbacks
):
    a = issue("welcome", player, club=club)
    b = issue("welcome", player, club=other_club)
    c = login(player)
    with django_capture_on_commit_callbacks(execute=True):
        resp = c.post(
            reverse("password_change"),
            {"old_password": "pw", "new_password1": STRONG, "new_password2": STRONG},
        )
    assert resp.status_code == 302
    _assert_dead(client, a)
    _assert_dead(client, b)


@pytest.mark.story("U406")
def test_failed_self_change_keeps_welcome_link(
    club, player, login, client, django_capture_on_commit_callbacks
):
    a = issue("welcome", player, club=club)
    c = login(player)
    with django_capture_on_commit_callbacks(execute=True):
        c.post(
            reverse("password_change"),
            {"old_password": "bad", "new_password1": STRONG, "new_password2": STRONG},
        )
    assert peek(a, "welcome") is not None


@pytest.mark.story("U406")
def test_email_reset_ends_welcome_links(club, player, client, django_capture_on_commit_callbacks):
    a = issue("welcome", player, club=club)
    token = issue("password_reset", player)
    with django_capture_on_commit_callbacks(execute=True):
        resp = client.post(f"/mail/reset/{token}/", {"password": STRONG, "confirm": STRONG})
    assert resp.status_code == 302
    _assert_dead(client, a)


@pytest.mark.story("U406")
def test_admin_temporary_ends_welcome_links(
    club, club_admin, player, login, client, django_capture_on_commit_callbacks
):
    player.must_change_password = True
    player.save()
    a = issue("welcome", player, club=club)
    m = Membership.objects.get(user=player, club=club)
    c = login(club_admin)
    with django_capture_on_commit_callbacks(execute=True):
        assert c.post(reverse("accounts:reset_password", args=[club.slug, m.pk])).status_code == 200
    _assert_dead(client, a)


@pytest.mark.story("U406")
def test_welcome_set_password_ends_other_welcome_links(
    club, player, client, django_capture_on_commit_callbacks
):
    a = issue("welcome", player, club=club)
    b = issue("welcome", player, club=club)
    with django_capture_on_commit_callbacks(execute=True):
        resp = client.post(f"/mail/welcome/{b}/", {"password": STRONG, "confirm": STRONG})
    assert resp.status_code == 302
    _assert_dead(client, a)


@pytest.mark.story("U952")
def test_self_change_ends_email_change_and_reset_links(
    club, player, login, django_capture_on_commit_callbacks
):
    change = issue("email_change", player, club=club, extra={"new_email": "n@test.com"})
    reset = issue("password_reset", player)
    c = login(player)
    with django_capture_on_commit_callbacks(execute=True):
        c.post(
            reverse("password_change"),
            {"old_password": "pw", "new_password1": STRONG, "new_password2": STRONG},
        )
    assert peek(change, "email_change") is None
    assert peek(reset, "password_reset") is None


@pytest.mark.story("U952")
def test_email_reset_ends_other_reset_and_email_change_links(
    club, player, client, django_capture_on_commit_callbacks
):
    change = issue("email_change", player, club=club, extra={"new_email": "n@test.com"})
    other_reset = issue("password_reset", player)
    token = issue("password_reset", player)
    with django_capture_on_commit_callbacks(execute=True):
        resp = client.post(f"/mail/reset/{token}/", {"password": STRONG, "confirm": STRONG})
    assert resp.status_code == 302
    assert peek(change, "email_change") is None
    assert peek(other_reset, "password_reset") is None


@pytest.mark.story("U952")
def test_failed_self_change_keeps_reset_and_email_change_links(
    club, player, login, django_capture_on_commit_callbacks
):
    change = issue("email_change", player, club=club, extra={"new_email": "n@test.com"})
    reset = issue("password_reset", player)
    c = login(player)
    with django_capture_on_commit_callbacks(execute=True):
        c.post(
            reverse("password_change"),
            {"old_password": "bad", "new_password1": STRONG, "new_password2": STRONG},
        )
    assert peek(change, "email_change") is not None
    assert peek(reset, "password_reset") is not None
