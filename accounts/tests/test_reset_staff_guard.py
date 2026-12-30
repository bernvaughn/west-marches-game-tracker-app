import pytest
from django.urls import reverse

from accounts.models import Membership
from accounts.permissions import can_reset_password
from mail.models import EmailMessage, OneTimeToken


@pytest.fixture
def staff_member(player):
    player.is_staff = True
    player.must_change_password = True
    player.save()
    return player


def reset_url(club, user):
    member = Membership.objects.get(club=club, user=user)
    return reverse("accounts:reset_password", args=[club.slug, member.pk])


@pytest.mark.story("U2387")
def test_club_admin_cannot_reset_staff(club_admin, staff_member):
    assert not can_reset_password(club_admin, staff_member)


@pytest.mark.story("U2387")
@pytest.mark.parametrize("must_change", [True, False])
def test_staff_reset_post_forbidden(club, club_admin_client, staff_member, must_change):
    staff_member.must_change_password = must_change
    staff_member.save()
    password = staff_member.password

    response = club_admin_client.post(reset_url(club, staff_member))

    assert response.status_code == 403
    staff_member.refresh_from_db()
    assert staff_member.password == password
    assert staff_member.must_change_password == must_change
    assert not OneTimeToken.objects.filter(user=staff_member).exists()


@pytest.mark.story("U2387")
def test_club_admin_cannot_show_staff_welcome_link(club, club_admin_client, staff_member):
    message = EmailMessage.objects.create(
        club=club,
        user=staff_member,
        kind=EmailMessage.Kind.WELCOME,
        to_address=staff_member.email,
        subject=f"Welcome to {club.name}",
        status=EmailMessage.Status.FAILED,
    )
    url = reverse("mail:welcome_show_link", args=[club.slug, message.pk])
    response = club_admin_client.post(url, follow=True)

    assert response.redirect_chain == [(reverse("accounts:whitelist", args=[club.slug]), 302)]
    assert "You cannot show a sign-in link for this account." in response.content.decode()
    assert not OneTimeToken.objects.filter(user=staff_member).exists()


@pytest.mark.story("U2387")
@pytest.mark.parametrize("must_change", [True, False])
def test_people_hides_only_staff_reset(
    club, club_admin_client, staff_member, other_player, must_change
):
    staff_member.must_change_password = must_change
    staff_member.save()
    response = club_admin_client.get(reverse("accounts:index", args=[club.slug]))

    assert response.status_code == 200
    assert staff_member.email in response.content.decode()
    assert reset_url(club, other_player) in response.content.decode()
    assert reset_url(club, staff_member) not in response.content.decode()


@pytest.mark.story("U2387")
def test_site_admin_can_reset_staff(club, site_admin, login, staff_member):
    assert can_reset_password(site_admin, staff_member)
    response = login(site_admin).post(reset_url(club, staff_member))
    assert response.status_code == 200
    staff_member.refresh_from_db()
    assert staff_member.check_password(response.context["temp_password"])


@pytest.mark.story("U2387")
def test_club_admin_can_reset_player(club, club_admin_client, player):
    player.must_change_password = True
    player.save()
    response = club_admin_client.post(reset_url(club, player))
    assert response.status_code == 200
    player.refresh_from_db()
    assert player.check_password(response.context["temp_password"])
