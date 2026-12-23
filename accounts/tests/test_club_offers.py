"""Email offers to join a club: story U558."""

from datetime import timedelta

import pytest
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts import invites
from accounts.models import JoinRequest, Membership, User
from accounts.tests.test_limits_players import fill_members  # noqa: F401
from mail.models import EmailMessage
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U558")]


def wl(club):
    return reverse("accounts:whitelist", args=[club.slug])


@pytest.fixture
def other_user():
    return User.objects.create_user("other@example.com", password="pw", display_name="Other")


def make_offer(club, user, created_by, **flags):
    return invites.offer_by_email(club, user.email, created_by=created_by, **flags)


@override_settings(MAIL_ENABLED=True)
def test_whitelist_existing_user_makes_offer(club, club_admin, login, other_user):
    resp = login(club_admin).post(
        wl(club),
        {
            "email": other_user.email,
            "display_name": "Other",
            "is_game_master": "on",
            "character_name": "Borin",
        },
        follow=True,
    )
    assert resp.status_code == 200
    assert User.objects.filter(email=other_user.email).count() == 1
    assert Membership.objects.filter(user=other_user, club=club).count() == 0
    assert not Character.objects.filter(club=club, owner__user=other_user).exists()
    offer = JoinRequest.objects.get(club=club, user=other_user, source=JoinRequest.Source.EMAIL)
    assert offer.status == JoinRequest.Status.PENDING
    assert offer.is_game_master
    assert offer.character_name == "Borin"
    assert f"We asked {other_user.email} to join." in resp.content.decode()
    messages_qs = EmailMessage.objects.filter(
        club=club, user=other_user, kind=EmailMessage.Kind.WELCOME
    )
    assert messages_qs.count() == 1
    assert reverse("offer_accept", args=[offer.pk]) in messages_qs.first().payload.text


@pytest.mark.story("U558")
def test_deactivated_member_offer_reactivates(club, club_admin, login, other_user):
    membership = Membership.objects.create(user=other_user, club=club)
    membership.deactivated_at = timezone.now()
    membership.save()

    resp = login(club_admin).post(
        wl(club),
        {"email": other_user.email, "display_name": "Other", "is_club_admin": "on"},
        follow=True,
    )
    assert resp.status_code == 200
    offer = JoinRequest.objects.get(club=club, user=other_user, source=JoinRequest.Source.EMAIL)

    client = login(other_user)
    resp = client.post(reverse("offer_accept", args=[offer.pk]), follow=True)
    assert resp.status_code == 200
    membership.refresh_from_db()
    assert membership.deactivated_at is None
    assert membership.is_club_admin
    assert Membership.objects.filter(user=other_user, club=club).count() == 1


@pytest.mark.story("U558")
def test_new_email_still_gets_temporary_password(club, club_admin, login):
    resp = login(club_admin).post(
        wl(club),
        {"email": "fresh@example.com", "display_name": "Fresh"},
        follow=True,
    )
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "Temporary password" in content
    assert "fresh@example.com" in content
    user = User.objects.get(email="fresh@example.com")
    assert Membership.objects.filter(user=user, club=club).count() == 1
    # The welcome-link path still queues a welcome email.
    resp = login(club_admin).post(
        wl(club),
        {
            "email": "fresh2@example.com",
            "display_name": "Fresh2",
            "send_welcome_link": True,
        },
    )
    assert resp.status_code == 302
    assert resp.url.endswith(reverse("accounts:whitelist", args=[club.slug]))
    assert EmailMessage.objects.filter(
        club=club, user__email="fresh2@example.com", kind=EmailMessage.Kind.WELCOME
    ).exists()


@pytest.mark.story("U558")
def test_get_accept_page_owner_and_others(club, club_admin, other_user, login):
    offer = make_offer(club, other_user, club_admin, character_name="Borin")
    url = reverse("offer_accept", args=[offer.pk])

    # Another user gets 404.
    resp = login(User.objects.create_user("stranger@example.com", password="pw")).get(url)
    assert resp.status_code == 404

    # Signed out redirects to login.
    resp = Client().get(url)
    assert resp.status_code == 302
    assert reverse("login") in resp.url

    # GET changes nothing.
    assert offer.status == JoinRequest.Status.PENDING
    assert not Membership.objects.filter(user=other_user, club=club).exists()

    # Owner gets 200.
    resp = login(other_user).get(url)
    assert resp.status_code == 200
    html = resp.content.decode()
    assert f"Invitation to {club.name}" in html
    assert "{{" not in html
    assert (
        "<h1" in html and f"Invitation to {club.name}" in html.split("<h1", 1)[1].split("</h1>")[0]
    )
    assert offer.status == JoinRequest.Status.PENDING


@pytest.mark.story("U558")
def test_post_accept_makes_membership_with_roles(club, club_admin, other_user, login):
    offer = make_offer(club, other_user, club_admin, is_club_admin=True, character_name="Borin")
    client = login(other_user)
    resp = client.post(reverse("offer_accept", args=[offer.pk]), follow=True)
    assert resp.redirect_chain[-1][0].endswith(reverse("club_home", args=[club.slug]))
    membership = Membership.objects.get(user=other_user, club=club)
    assert membership.is_club_admin and not membership.is_game_master
    assert Character.objects.filter(club=club, owner=membership, name="Borin").exists()
    offer.refresh_from_db()
    assert offer.status == JoinRequest.Status.APPROVED


@pytest.mark.story("U861")
@pytest.mark.parametrize(("required", "level", "xp"), [(True, 5, 6500), (False, None, None)])
def test_offer_character_starts_at_base_xp(
    club, club_admin, other_user, login, required, level, xp
):
    club.starting_level = 5
    club.require_starting_level = required
    club.save(update_fields=["starting_level", "require_starting_level"])
    offer = make_offer(club, other_user, club_admin, character_name="Borin")

    response = login(other_user).post(reverse("offer_accept", args=[offer.pk]))

    assert response.status_code == 302
    character = Character.objects.get(club=club, owner__user=other_user, name="Borin")
    assert character.level == level
    assert character.xp == xp


@pytest.mark.story("U558")
def test_post_decline(club, club_admin, other_user, login):
    offer = make_offer(club, other_user, club_admin)
    client = login(other_user)
    resp = client.post(reverse("offer_decline", args=[offer.pk]), follow=True)
    assert resp.status_code == 200
    offer.refresh_from_db()
    assert offer.status == JoinRequest.Status.DECLINED
    assert not Membership.objects.filter(user=other_user, club=club).exists()


@pytest.mark.story("U558")
def test_expired_offer_shows_message(club, club_admin, other_user, login):
    offer = make_offer(club, other_user, club_admin)
    offer.expires_at = timezone.now() - timedelta(days=1)
    offer.save()
    url = reverse("offer_accept", args=[offer.pk])

    resp = login(other_user).get(url)
    assert resp.status_code == 200
    assert "has expired" in resp.content.decode()
    offer.refresh_from_db()
    assert offer.status == JoinRequest.Status.PENDING  # GET changes nothing

    resp = login(other_user).post(url, follow=True)
    assert resp.status_code == 200
    assert "has expired" in resp.content.decode()
    assert not Membership.objects.filter(user=other_user, club=club).exists()


@pytest.fixture
def free_club(club, club_admin):
    """A free-plan club (fixture reused from test_limits_players.py)."""
    owner = User.objects.create_user("owner@example.com", password="pw", plan="free")
    club.owner = owner
    club.save()
    return club


@pytest.mark.story("U558")
def test_player_limit_at_accept(free_club, club_admin_client, other_user, login):
    fill_members(free_club, 9)
    resp = club_admin_client.post(
        wl(free_club), {"email": other_user.email, "display_name": "Other"}
    )
    assert resp.status_code == 302
    offer = JoinRequest.objects.get(
        club=free_club, user=other_user, source=JoinRequest.Source.EMAIL
    )
    fill_members(free_club, 10)

    resp = login(other_user).post(reverse("offer_accept", args=[offer.pk]), follow=True)
    assert resp.status_code == 200
    assert "limit" in resp.content.decode().lower()
    assert not Membership.objects.filter(user=other_user, club=free_club).exists()


@pytest.mark.story("U558")
def test_home_lists_invitation_and_waiting(club, other_club, club_admin, other_user, login):
    offer = make_offer(club, other_user, club_admin)
    JoinRequest.objects.create(
        club=other_club,
        user=other_user,
        source=JoinRequest.Source.LINK,
        status=JoinRequest.Status.PENDING,
        created_by=other_user,
    )
    resp = login(other_user).get(reverse("home"))
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "Invitations" in content
    assert club.name in content
    assert reverse("offer_accept", args=[offer.pk]) in content
    assert reverse("offer_decline", args=[offer.pk]) in content
    assert "Waiting for approval" in content
    assert other_club.name in content


@pytest.mark.story("U950")
def test_whitelist_refuses_unconfirmed_account(club, club_admin, login, other_user, mailoutbox):
    other_user.email_unconfirmed_since = timezone.now()
    other_user.save(update_fields=["email_unconfirmed_since"])
    resp = login(club_admin).post(wl(club), {"email": other_user.email}, follow=True)
    assert "has not confirmed their email yet" in resp.content.decode()
    assert not JoinRequest.objects.filter(club=club, user=other_user).exists()
    assert not EmailMessage.objects.filter(user=other_user).exists()
    assert len(mailoutbox) == 0


@pytest.mark.story("U950")
def test_accept_view_refuses_unconfirmed_user(club, club_admin, other_user, login):
    offer = make_offer(club, other_user, club_admin, is_club_admin=True)
    other_user.email_unconfirmed_since = timezone.now()
    other_user.save(update_fields=["email_unconfirmed_since"])
    resp = login(other_user).post(reverse("offer_accept", args=[offer.pk]), follow=True)
    assert "Confirm your email first" in resp.content.decode()
    assert not Membership.objects.filter(user=other_user, club=club).exists()
    offer.refresh_from_db()
    assert offer.status == JoinRequest.Status.PENDING
