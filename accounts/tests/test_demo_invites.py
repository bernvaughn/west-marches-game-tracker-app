import pytest
from django.core.management import call_command
from django.test import override_settings

from accounts.models import ClubInviteLink, JoinRequest, User

pytestmark = [pytest.mark.story("U638"), pytest.mark.django_db]


def test_invites_are_seeded_once():
    call_command("seed_demo")
    assert ClubInviteLink.objects.filter(label="Discord #recruiting").first().is_live()
    assert not ClubInviteLink.objects.get(label="Autumn one-shot sign-up").is_live()
    request = JoinRequest.objects.get()
    assert request.user.email == "rowan@example.com"
    assert request.user.email_unconfirmed_since is None
    call_command("seed_demo")
    assert ClubInviteLink.objects.count() == 2
    assert JoinRequest.objects.count() == 1


@override_settings(DEMO_MODE=True)
def test_nothing_is_seeded_in_demo_mode():
    call_command("seed_demo")
    assert not ClubInviteLink.objects.exists()
    assert not JoinRequest.objects.exists()
    assert not User.objects.filter(email="rowan@example.com").exists()
