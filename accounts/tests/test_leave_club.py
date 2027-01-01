import pytest
from django.urls import reverse

from accounts.models import Membership, Message
from agent_access.models import AgentConnection
from agent_access.tokens import create_token

pytestmark = pytest.mark.django_db


def leave_url(club):
    return reverse("accounts:leave_club", args=[club.slug])


@pytest.mark.story("U1395")
def test_leave_page_text(login, club, player):
    r = login(player).get(leave_url(club))
    assert r.status_code == 200
    body = r.content.decode()
    assert "Your characters and their history stay in the club." in body
    assert "A club admin can add you back. You lose access now." in body


@pytest.mark.story("U1395")
def test_leave_deactivates_and_revokes(login, club, player):
    create_token(player, club, "Personal")
    r = login(player).post(leave_url(club))
    assert r.status_code == 302 and r.url == reverse("home")
    m = Membership.objects.get(user=player, club=club)
    assert m.deactivated_at is not None
    assert m.deactivated_reason == "left"
    assert m.deactivated_by == player
    assert not m.is_game_master and not m.is_club_admin
    conns = AgentConnection.objects.filter(user=player, club=club)
    assert conns.exists() and all(c.revoked_at for c in conns)


@pytest.mark.story("U1396")
def test_owner_cannot_leave(login, club, club_admin):
    club.owner = club_admin
    club.save()
    c = login(club_admin)
    body = c.get(leave_url(club)).content.decode()
    assert "Transfer the club first" in body
    assert reverse("accounts:club_transfer", args=[club.slug]) in body
    assert c.post(leave_url(club)).status_code == 200
    assert Membership.objects.current().filter(user=club_admin, club=club).exists()


@pytest.mark.story("U1396")
def test_last_admin_cannot_leave(login, club, club_admin):
    assert club.owner_id != club_admin.pk
    r = login(club_admin).post(leave_url(club))
    assert r.status_code == 200
    assert "last club admin" in r.content.decode()
    assert Membership.objects.current().filter(user=club_admin, club=club).exists()


@pytest.mark.story("U1398")
def test_club_url_after_leaving_and_after_removal(login, club, player, club_admin):
    c = login(player)
    c.post(leave_url(club))
    r = c.get(reverse("club_home", args=[club.slug]))
    assert r.status_code == 403
    assert "You left this club" in r.content.decode()
    m = Membership.objects.get(user=player, club=club)
    m.deactivated_reason = "removed"
    m.save()
    body = c.get(reverse("club_home", args=[club.slug])).content.decode()
    assert "A club admin deactivated" in body


@pytest.mark.story("U1399")
def test_admins_get_an_open_message(login, club, player, club_admin):
    login(player).post(leave_url(club))
    msg = Message.objects.get(club=club)
    assert msg.status == Message.Status.OPEN
    assert player.display_name in msg.body
    assert player.email not in msg.body


@pytest.mark.story("U1395")
def test_site_admin_without_membership_gets_404(login, club, site_admin):
    assert login(site_admin).get(leave_url(club)).status_code == 404


@pytest.mark.story("U1395")
def test_cannot_leave_other_club(login, other_club, player):
    assert login(player).post(leave_url(other_club)).status_code == 404


@pytest.mark.story("U235302")
def test_your_clubs_hides_leave_for_only_admin(login, club, club_admin):
    body = login(club_admin).get(reverse("your_clubs")).content.decode()
    assert leave_url(club) not in body
    assert "You are the only club admin, so you cannot leave." in body


@pytest.mark.story("U235302")
def test_your_clubs_hides_leave_for_owner(login, club, club_admin):
    club.owner = club_admin
    club.save()
    body = login(club_admin).get(reverse("your_clubs")).content.decode()
    assert leave_url(club) not in body
    assert "You own this club." in body


@pytest.mark.story("U235302")
def test_your_clubs_offers_leave_to_player_and_second_admin(login, club, player, club_admin):
    assert leave_url(club) in login(player).get(reverse("your_clubs")).content.decode()
    Membership.objects.filter(user=player, club=club).update(is_club_admin=True)
    assert leave_url(club) in login(club_admin).get(reverse("your_clubs")).content.decode()
