"""View tests for the custom value review page."""

import pytest
from django.urls import reverse

from accounts.approvals import pending_approvals
from accounts.models import Membership
from character_build.build import load_build
from character_options.models import CharacterClass, CustomValueReview, OptionFeature, Species
from player_characters.models import Character

pytestmark = pytest.mark.story("U517")


def _char(club, player, name, **kw):
    owner = Membership.objects.get(user=player, club=club)
    return Character.objects.create(club=club, owner=owner, name=name, **kw)


def _url(club, name):
    return reverse(f"character_options:{name}", args=[club.slug])


@pytest.mark.django_db
def test_page_lists_groups_with_characters_and_players(club, player, club_admin_client):
    _char(club, player, "Aria", species="Elfish")
    _char(club, player, "Bo", species="  elfish")
    response = club_admin_client.get(_url(club, "custom_values"))
    assert response.status_code == 200
    body = response.content.decode()
    assert "Aria" in body and "Bo" in body and "Player" in body
    assert body.count("Add as option") == 1


@pytest.mark.django_db
def test_add_renames_links_all_and_opens_features(club, player, club_admin_client):
    a = _char(club, player, "Aria", species="elfish")
    b = _char(club, player, "Bo", species="Elfish ")
    response = club_admin_client.post(
        _url(club, "custom_add"),
        {"kind": "species", "key": "elfish", "name": "Elf-kin", "edition": ""},
    )
    option = Species.objects.get(club=club, name="Elf-kin")
    assert response.status_code == 302
    assert response.url == reverse(
        "character_options:feature_list", args=[club.slug, "species", option.pk]
    )
    for ch in (a, b):
        ch.refresh_from_db()
        assert ch.species_option == option and ch.species == "Elf-kin"
    OptionFeature.objects.create(club=club, species=option, name="Elf Sight", level=1)
    assert [f.name for f in load_build(a).features] == ["Elf Sight"]


@pytest.mark.django_db
def test_add_duplicate_name_shows_error_and_links_nothing(club, player, club_admin_client):
    Species.objects.create(club=club, name="Elf")
    a = _char(club, player, "Aria", species="elfish")
    response = club_admin_client.post(
        _url(club, "custom_add"), {"kind": "species", "key": "elfish", "name": "elf"}
    )
    assert response.status_code == 400
    assert "already exists" in response.content.decode()
    a.refresh_from_db()
    assert a.species_option_id is None


@pytest.mark.django_db
def test_match_links_and_repeat_links_nothing(club, player, club_admin_client):
    a = _char(club, player, "Aria", char_class="Fightr")
    option = CharacterClass.objects.create(club=club, name="Fighter")
    data = {"kind": "classes", "key": "fightr", "option": option.pk}
    assert club_admin_client.post(_url(club, "custom_match"), data).status_code == 302
    a.refresh_from_db()
    assert a.class_option == option and a.char_class == "Fighter"
    club_admin_client.post(_url(club, "custom_match"), data)
    assert CustomValueReview.objects.filter(outcome="matched").count() == 1


@pytest.mark.django_db
def test_match_option_of_other_club_is_404(club, other_club, player, club_admin_client):
    _char(club, player, "Aria", species="Elfish")
    foreign = Species.objects.create(club=other_club, name="Elf")
    response = club_admin_client.post(
        _url(club, "custom_match"), {"kind": "species", "key": "elfish", "option": foreign.pk}
    )
    assert response.status_code == 404


@pytest.mark.django_db
def test_keep_custom_clears_one_character_and_shows_custom_badge(club, player, club_admin_client):
    a = _char(club, player, "Aria", species="Elfish")
    b = _char(club, player, "Bo", species="Elfish")
    response = club_admin_client.post(
        _url(club, "custom_keep"), {"kind": "species", "character": a.pk}
    )
    assert response.status_code == 302
    page = club_admin_client.get(reverse("characters:detail", args=[club.slug, a.pk]))
    assert "waiting for admin review" not in page.content.decode()
    page = club_admin_client.get(reverse("characters:detail", args=[club.slug, b.pk]))
    assert "waiting for admin review" in page.content.decode()
    a.refresh_from_db()
    assert a.species == "Elfish"


@pytest.mark.django_db
def test_keep_character_of_other_club_is_404(club, other_club, club_admin_client):
    from accounts.models import User

    stranger = User.objects.create_user("s@example.com", password="pw", display_name="S")
    Membership.objects.create(user=stranger, club=other_club)
    foreign = _char(other_club, stranger, "Far", species="Elfish")
    response = club_admin_client.post(
        _url(club, "custom_keep"), {"kind": "species", "character": foreign.pk}
    )
    assert response.status_code == 404


@pytest.mark.django_db
def test_prompt_stays_until_feature_or_dismissed(club, player, club_admin_client):
    _char(club, player, "Aria", species="Elfish")
    club_admin_client.post(
        _url(club, "custom_add"), {"kind": "species", "key": "elfish", "name": "Elf-kin"}
    )
    page = club_admin_client.get(_url(club, "custom_values")).content.decode()
    assert "has no features yet" in page
    option = Species.objects.get(club=club, name="Elf-kin")
    club_admin_client.post(_url(club, "custom_dismiss"), {"kind": "species", "option": option.pk})
    page = club_admin_client.get(_url(club, "custom_values")).content.decode()
    assert "has no features yet" not in page


@pytest.mark.django_db
def test_approvals_count_for_admin_only(club, player, club_admin, game_master, login):
    from django.test import RequestFactory

    _char(club, player, "Aria", species="Elfish")
    for user, expected in ((club_admin, 1), (game_master, 0)):
        request = RequestFactory().get("/")
        request.user = user
        request.club = club
        request.membership = Membership.objects.get(user=user, club=club)
        labels = [a for a in pending_approvals(request) if "Custom" in a.label]
        assert (labels[0].count if labels else 0) == expected


@pytest.mark.django_db
@pytest.mark.parametrize("who", ["game_master", "player"])
@pytest.mark.parametrize("name", ["custom_values", "custom_add", "custom_match"])
def test_non_admins_get_404(club, login, request, who, name):
    user = request.getfixturevalue(who)
    client = login(user)
    url = _url(club, name)
    response = client.get(url) if name == "custom_values" else client.post(url, {})
    assert response.status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize("name", ["custom_add", "custom_match", "custom_keep", "custom_dismiss"])
def test_actions_reject_get(club, club_admin_client, name):
    assert club_admin_client.get(_url(club, name)).status_code == 405
