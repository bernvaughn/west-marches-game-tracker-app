import pytest
from django.urls import reverse

from accounts import invites
from accounts.models import JoinRequest, Membership, User
from accounts.names import person_label, person_name

pytestmark = pytest.mark.django_db

EMAIL = "new.person@example.com"


@pytest.fixture
def nameless(club):
    user = User.objects.create_user(email=EMAIL, display_name="")
    Membership.objects.create(user=user, club=club)
    return user


@pytest.mark.story("U1356")
def test_person_label_branches():
    named = User(email=EMAIL, display_name=" Ann ")
    blank = User(email=EMAIL, display_name="   ")
    assert person_label(named, False) == "Ann"
    assert person_label(blank, True) == "new.person"
    assert person_label(blank, False) == "Member"
    assert person_label(User(email="", display_name=""), True) == "Member"
    assert person_name(blank) == "new.person"


@pytest.mark.story("U1356")
def test_people_page_admin_sees_email_name(login, club, club_admin, nameless):
    html = login(club_admin).get(reverse("accounts:index", args=[club.slug])).content.decode()
    assert "new.person" in html


@pytest.mark.story("U1356")
def test_people_page_player_and_gm_see_member(login, club, player, game_master, nameless):
    for viewer in (player, game_master):
        html = login(viewer).get(reverse("accounts:index", args=[club.slug])).content.decode()
        assert "Member" in html
        assert "new.person" not in html


@pytest.mark.story("U1356")
def test_join_request_list_uses_email_name(login, club, club_admin, nameless):
    asker = User.objects.create_user(email="asker.one@example.com", display_name="")
    JoinRequest.objects.create(
        club=club, user=asker, source=JoinRequest.Source.LINK, created_by=asker
    )
    html = login(club_admin).get(reverse("invites:requests", args=[club.slug])).content.decode()
    assert "asker.one" in html


@pytest.mark.story("U1355")
def test_invite_rows_give_name_and_role(club, club_admin):
    user = User.objects.create_user(email=EMAIL, display_name="")
    Membership.objects.create(user=user, club=club, is_game_master=True)
    from accounts.models import WhitelistEntry

    WhitelistEntry.objects.create(club=club, email=EMAIL)
    rows = invites.invite_rows(club)
    row = next(r for r in rows if r.email == EMAIL)
    assert row.name == "new.person"
    assert row.role_text == "Game master"
    assert row.is_game_master and not row.is_club_admin


@pytest.mark.story("U1355")
def test_invite_page_has_name_and_role_columns(login, club, club_admin, nameless):
    from accounts.models import WhitelistEntry

    WhitelistEntry.objects.create(club=club, email=EMAIL)
    html = login(club_admin).get(reverse("accounts:whitelist", args=[club.slug])).content.decode()
    assert '<th class="wm-col-optional">Name</th>' in html
    assert '<th class="wm-col-optional">Role</th>' in html
    assert "new.person · Player" in html
