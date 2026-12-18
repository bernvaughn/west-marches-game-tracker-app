import pytest
from django.urls import reverse

from accounts import invites
from accounts.models import JoinRequest, Membership, User
from accounts.tests.test_invites_service import fill_members, free_club

pytestmark = [pytest.mark.django_db, pytest.mark.story("U557")]


def _asker(club, admin, email="asker@example.com", name="Ada Asker", label="Flyer"):
    link = invites.create_link(club, created_by=admin, label=label)
    user = User.objects.create_user(email, password="pw", display_name=name)
    return invites.request_to_join(link, user)


def _url(name, club, *args):
    return reverse(f"invites:{name}", args=[club.slug, *args])


def test_page_lists_requests_and_offers(club, club_admin, login):
    _asker(club, club_admin)
    guest = User.objects.create_user("guest@example.com", password="pw")
    invites.offer_by_email(club, "guest@example.com", created_by=club_admin)
    r = login(club_admin).get(_url("requests", club))
    body = r.content.decode()
    assert r.status_code == 200
    assert "Ada Asker" in body and "asker@example.com" in body and "Flyer" in body
    assert guest.email not in body
    assert body.count("Approve ") == 1


def test_approve_makes_player(club, club_admin, login):
    jr = _asker(club, club_admin)
    r = login(club_admin).post(_url("approve", club, jr.pk))
    assert r.status_code == 302
    m = Membership.objects.get(club=club, user=jr.user)
    assert not m.is_club_admin and not m.is_game_master
    jr.refresh_from_db()
    assert jr.status == "approved"


def test_approve_at_limit_shows_notice(club, club_admin, login):
    free_club(club)
    fill_members(club, 10)
    jr = _asker(club, club_admin)
    r = login(club_admin).post(_url("approve", club, jr.pk))
    body = r.content.decode()
    assert r.status_code == 200
    assert reverse("plans") in body
    assert not Membership.objects.filter(club=club, user=jr.user).exists()
    jr.refresh_from_db()
    assert jr.status == "pending"


def test_decline(club, club_admin, login):
    jr = _asker(club, club_admin)
    c = login(club_admin)
    assert c.post(_url("decline", club, jr.pk)).status_code == 302
    jr.refresh_from_db()
    assert jr.status == "declined"
    assert "Nobody is waiting." in c.get(_url("requests", club)).content.decode()


def test_non_admins_403_and_get_405_and_other_club_404(
    club, other_club, club_admin, game_master, player, login
):
    jr = _asker(club, club_admin)
    for user in (player, game_master):
        c = login(user)
        assert c.get(_url("requests", club)).status_code == 403
        assert c.post(_url("approve", club, jr.pk)).status_code == 403
        assert c.post(_url("decline", club, jr.pk)).status_code == 403
    assert login(club_admin).get(_url("approve", club, jr.pk)).status_code == 405
    other_admin = User.objects.create_user("oa@example.com", password="pw")
    Membership.objects.create(user=other_admin, club=other_club, is_club_admin=True)
    c = login(other_admin)
    assert c.post(_url("approve", other_club, jr.pk)).status_code == 404
    assert JoinRequest.objects.get(pk=jr.pk).status == "pending"


def test_people_entry_for_admin_only(club, club_admin, game_master, login):
    _asker(club, club_admin)
    people = reverse("accounts:index", args=[club.slug])
    body = login(club_admin).get(people).content.decode()
    assert "Waiting to join (1)" in body
    assert _url("requests", club) in body
    assert "Waiting to join" not in login(game_master).get(people).content.decode()
