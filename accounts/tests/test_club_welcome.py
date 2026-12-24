import pytest
from django.test import override_settings
from django.urls import reverse

from accounts.first_steps import STEPS
from accounts.forms.clubs import ClubCreateForm
from accounts.models import User
from mail.models import EmailMessage, OneTimeToken
from mail.suppression import suppress

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1047")]

NEW = "site_club_new"


def _post(client, **over):
    data = {
        "name": "Club C",
        "slug": "",
        "admin_email": "boss@example.com",
        "admin_display_name": "Boss",
        "timezone": "UTC",
        "sign_in": "link",
    }
    data.update(over)
    return client.post(reverse(NEW), data)


def test_form_default_is_link():
    form = ClubCreateForm()
    assert form.fields["sign_in"].initial == "link"
    assert "password" in dict(form.fields["sign_in"].choices)


@override_settings(MAIL_ENABLED=True)
def test_link_path(site_admin, login, django_capture_on_commit_callbacks):
    c = login(site_admin)
    with django_capture_on_commit_callbacks(execute=True):
        r = _post(c)
    assert "temp_password" not in r.context
    assert "We emailed a sign-in link to" in r.content.decode()
    msgs = EmailMessage.objects.filter(kind="welcome", to_address="boss@example.com")
    assert msgs.count() == 1
    text = msgs[0].payload.text
    assert "Club C" in text and "7 days" in text and "/mail/welcome/" in text
    assert all(label in text for _k, label, _u in STEPS)
    user = User.objects.get(email="boss@example.com")
    assert OneTimeToken.objects.filter(purpose="welcome", user=user, used_at=None).count() == 1


@override_settings(MAIL_ENABLED=True)
def test_password_choice(site_admin, login, django_capture_on_commit_callbacks):
    c = login(site_admin)
    with django_capture_on_commit_callbacks(execute=True):
        r = _post(c, sign_in="password")
    assert r.context["temp_password"] in r.content.decode()
    assert not EmailMessage.objects.filter(kind="welcome").exists()


@override_settings(MAIL_ENABLED=False)
def test_email_off_falls_back(site_admin, login, django_capture_on_commit_callbacks):
    c = login(site_admin)
    with django_capture_on_commit_callbacks(execute=True):
        r = _post(c)
    assert r.context["temp_password"]
    assert "Email is off for this site" in r.content.decode()
    assert not EmailMessage.objects.filter(kind="welcome").exists()


@override_settings(MAIL_ENABLED=True)
def test_suppressed_falls_back(site_admin, login, django_capture_on_commit_callbacks):
    suppress("boss@example.com", "manual")
    c = login(site_admin)
    with django_capture_on_commit_callbacks(execute=True):
        r = _post(c)
    assert r.context["temp_password"]
    assert "does not take email" in r.content.decode()
    assert not EmailMessage.objects.filter(kind="welcome").exists()


@override_settings(MAIL_ENABLED=True)
def test_existing_account(site_admin, login, player, django_capture_on_commit_callbacks):
    c = login(site_admin)
    with django_capture_on_commit_callbacks(execute=True):
        r = _post(c, admin_email=player.email, confirm_existing="1")
    assert "temp_password" not in r.context
    msgs = EmailMessage.objects.filter(kind="welcome", to_address=player.email)
    assert msgs.count() == 1
    text = msgs[0].payload.text
    assert "Sign in as usual" in text
    assert "/mail/welcome/" not in text
    assert not OneTimeToken.objects.filter(purpose="welcome", user=player).exists()


@override_settings(MAIL_ENABLED=True)
def test_temp_password_never_emailed(site_admin, login, django_capture_on_commit_callbacks):
    c = login(site_admin)
    with django_capture_on_commit_callbacks(execute=True):
        r = _post(c, sign_in="password")
    pw = r.context["temp_password"]
    from mail.models import EmailPayload

    assert not EmailPayload.objects.filter(text__contains=pw).exists()
