import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from mail.models import EmailMessage
from map.models import XPLevel
from map.xp import DEFAULT_XP_TABLE

pytestmark = pytest.mark.django_db

NEW = "site_club_new"
LIST = "site_clubs"


def _post(client, **over):
    data = {
        "name": "Club C",
        "slug": "",
        "admin_email": "Boss@Example.com",
        "admin_display_name": "Boss",
        "timezone": "UTC",
        "sign_in": "password",
    }
    data.update(over)
    return client.post(reverse(NEW), data)


@pytest.mark.story("U12")
def test_create_club_new_admin(site_admin, login):
    c = login(site_admin)
    r = _post(c)
    assert r.status_code == 200
    club = Club.objects.get(slug="club-c")
    assert XPLevel.objects.filter(club=club).count() == len(DEFAULT_XP_TABLE)
    user = User.objects.get(email="boss@example.com")
    assert Membership.objects.get(user=user, club=club).is_club_admin
    assert user.must_change_password
    assert "no-store" in r["Cache-Control"]
    pw = r.context["temp_password"]
    assert pw in r.content.decode()
    assert pw not in c.get(reverse(LIST)).content.decode()
    admin = login(user)
    home = reverse("club_home", args=["club-c"])
    r = admin.get(home)
    assert r.status_code == 302
    assert r["Location"] == reverse("password_change")
    user.must_change_password = False
    user.save(update_fields=["must_change_password"])
    assert admin.get(home).status_code == 200


@pytest.mark.story("U12")
def test_slug_blank_and_duplicate(site_admin, login, club):
    c = login(site_admin)
    _post(c, name="My New Club")
    assert Club.objects.filter(slug="my-new-club").exists()
    before = Club.objects.count()
    r = _post(c, name="Other", slug="club-a")
    assert r.status_code == 200
    assert "slug" in r.context["form"].errors
    assert Club.objects.count() == before


@pytest.mark.story("U120")
def test_existing_email_shows_notice_before_creating(site_admin, login, player):
    before = Club.objects.count()
    r = _post(login(site_admin), admin_email=player.email.upper())
    body = r.content.decode()
    assert r.status_code == 200
    assert "This email already has an account." in body
    assert 'name="confirm_existing"' in body and 'value="1"' in body
    assert r.context["existing_user"] == player
    assert Club.objects.count() == before
    assert not Membership.objects.filter(user=player, club__slug="club-c").exists()


@pytest.mark.story("U120")
def test_new_email_shows_no_notice(site_admin, login):
    r = _post(login(site_admin))
    assert "already has an account" not in r.content.decode()
    assert Club.objects.filter(slug="club-c").exists()


@pytest.mark.story("U120")
def test_confirming_existing_email_creates_the_club(site_admin, login, player):
    c = login(site_admin)
    first = _post(c, admin_email=player.email)
    assert first.context["existing_user"] == player
    r = _post(c, admin_email=player.email, confirm_existing="1")
    club = Club.objects.get(slug="club-c")
    assert Membership.objects.get(user=player, club=club).is_club_admin
    assert "existing_user" not in r.context


@pytest.mark.story("U12")
def test_existing_user_keeps_password(site_admin, login, player):
    r = _post(login(site_admin), admin_email=player.email, confirm_existing="1")
    club = Club.objects.get(slug="club-c")
    player.refresh_from_db()
    assert player.check_password("pw")
    assert Membership.objects.get(user=player, club=club).is_club_admin
    assert "temp_password" not in r.context
    assert "Their password is unchanged" in r.content.decode()


@pytest.mark.story("U12")
def test_list_shows_counts_and_links(site_admin, login, club, player):
    body = login(site_admin).get(reverse(LIST)).content.decode()
    assert reverse("club_home", args=["club-a"]) in body
    assert "1 member" in body


@pytest.mark.story("U12")
@pytest.mark.parametrize("who", ["club_admin", "player"])
def test_non_site_admin_403(who, request, login):
    c = login(request.getfixturevalue(who))
    assert c.get(reverse(LIST)).status_code == 403
    assert c.get(reverse(NEW)).status_code == 403
    assert _post(c).status_code == 403
    assert not Club.objects.filter(slug="club-c").exists()


@pytest.mark.story("U12")
def test_switcher_member_sees_only_own_club(player, login, club, other_club):
    c = login(player)
    # Players are redirected to dashboard, follow the redirect
    response = c.get(reverse("club_home", args=["club-a"]), follow=True)
    body = response.content.decode()
    # Club switcher should show current club
    assert reverse("club_home", args=["club-a"]) in body
    # Should not show other club
    assert reverse("club_home", args=["club-b"]) not in body
    # Other club should 404
    assert c.get(reverse("club_home", args=["club-b"])).status_code == 404


@pytest.mark.story("U12")
def test_switcher_site_admin_sees_all(site_admin, login, club, other_club):
    body = login(site_admin).get(reverse("club_home", args=["club-a"])).content.decode()
    assert reverse("club_home", args=["club-a"]) in body
    assert reverse("club_home", args=["club-b"]) in body


@pytest.mark.story("U1018")
@pytest.mark.parametrize("extra", [{}, {"confirm_existing": "1"}])
def test_unconfirmed_admin_email_refused(site_admin, login, extra):
    u = User.objects.create_user("boss@example.com", password="pw")
    u.email_unconfirmed_since = timezone.now()
    u.save(update_fields=["email_unconfirmed_since"])
    r = _post(login(site_admin), **extra)
    assert "not confirmed yet" in r.content.decode()
    assert not Club.objects.filter(slug="club-c").exists()


@pytest.mark.story("U1018")
def test_unconfirmed_owner_email_refused(site_admin, login):
    u = User.objects.create_user("own@example.com", password="pw")
    u.email_unconfirmed_since = timezone.now()
    u.save(update_fields=["email_unconfirmed_since"])
    r = _post(login(site_admin), admin_email="new@example.com", owner_email="own@example.com")
    assert "not confirmed yet" in r.content.decode()
    assert not Club.objects.filter(slug="club-c").exists()


@pytest.mark.story("U1380")
def test_new_form_has_plan_select_with_help(site_admin, login):
    r = login(site_admin).get(reverse(NEW))
    html = r.content.decode()
    assert 'name="plan"' in html
    assert '<option value="free" selected>' in html
    assert "The plan belongs to the owner&#x27;s account and covers all of their clubs." in html


@pytest.mark.story("U1383")
def test_created_page_names_plan_and_links_accounts(site_admin, login):
    r = _post(login(site_admin), plan="plus")
    html = r.content.decode()
    assert r.context["plan_name"] == "Plus"
    assert reverse("site_accounts") + "?q=boss%40example.com" in html
    assert User.objects.get(email="boss@example.com").plan == "plus"


@pytest.mark.story("U1383")
def test_room_refusal_links_to_accounts(site_admin, login):
    owner = User.objects.create_user("boss@example.com", password="pw", display_name="B")
    Club.objects.create(name="Old", slug="old", owner=owner)
    c = login(site_admin)
    r = _post(c, confirm_existing="1", plan="free", confirm_plan="1")
    assert Club.objects.filter(owner=owner).count() == 1
    assert reverse("site_accounts") + "?q=boss%40example.com" in r.content.decode()


@pytest.mark.story("U1397")
def test_switcher_hides_club_after_leaving(player, login, club, other_club):
    Membership.objects.create(user=player, club=other_club)
    c = login(player)
    assert reverse("club_home", args=["club-b"]) in c.get(reverse("home")).content.decode()
    c.post(reverse("accounts:leave_club", args=["club-b"]))
    body = c.get(reverse("club_home", args=["club-a"]), follow=True).content.decode()
    assert reverse("club_home", args=["club-b"]) not in body


@pytest.mark.story("E13")
@pytest.mark.parametrize("mail_on", [True, False])
def test_new_club_link_discards_hidden_password(site_admin, login, settings, mail_on):
    settings.MAIL_ENABLED = mail_on
    _post(login(site_admin), sign_in="link")
    user = User.objects.get(email="boss@example.com")
    assert user.has_usable_password() is not mail_on
    assert not EmailMessage.objects.filter(user=user, kind="password_changed").exists()
    assert user.must_change_password
