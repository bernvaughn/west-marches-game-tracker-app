"""Tests for the proficiency marks modal."""

import pytest
from django.urls import reverse
from django.utils import timezone

from character_build.models import ProficiencyMark
from character_options.models import CharacterClass, OptionFeature

HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def url(club, character):
    return reverse("character_build:marks", args=[club.slug, character.pk])


def data(**extra):
    return {k: v for k, v in extra.items()}


@pytest.mark.django_db
@pytest.mark.story("U324")
@pytest.mark.parametrize("who", ["player", "game_master", "club_admin"])
def test_allowed_users_can_open_and_save(who, request, url, character, login):
    user = request.getfixturevalue(who)
    client = login(user)
    response = client.get(url, **HX)
    assert response.status_code == 200
    assert "Edit proficiencies" in response.content.decode()
    response = client.post(
        url,
        {
            "skill_stealth": "expertise",
            "skill_stealth_note": "Skilled",
            "save_wisdom": "proficient",
        },
        **HX,
    )
    assert response.status_code == 204
    marks = {(m.kind, m.key): m for m in ProficiencyMark.objects.filter(character=character)}
    assert marks[("skill", "stealth")].level == "expertise"
    assert marks[("skill", "stealth")].note == "Skilled"
    assert marks[("save", "wisdom")].by is not None
    assert len(marks) == 2


@pytest.mark.django_db
@pytest.mark.story("U324")
def test_others_are_refused(url, character, login, other_player, player):
    assert login(other_player).get(url, **HX).status_code == 403
    assert login(other_player).post(url, {"skill_stealth": "proficient"}).status_code == 403
    character.archived_at = timezone.now()
    character.save()
    assert login(player).get(url, **HX).status_code == 403


@pytest.mark.django_db
@pytest.mark.story("U324")
def test_other_club_admin_gets_404(url, other_club, login):
    from accounts.models import Membership, User

    user = User.objects.create_user("x@example.com", password="pw", display_name="X")
    Membership.objects.create(user=user, club=other_club, is_club_admin=True)
    assert login(user).get(url, **HX).status_code == 404


@pytest.mark.django_db
@pytest.mark.story("U324")
def test_none_deletes_and_unchanged_rows_keep_stamp(url, character, login, player):
    client = login(player)
    client.post(url, {"skill_stealth": "proficient", "skill_arcana": "proficient"}, **HX)
    stamp = ProficiencyMark.objects.get(character=character, key="arcana").at
    client.post(url, {"skill_stealth": "none", "skill_arcana": "proficient"}, **HX)
    assert not ProficiencyMark.objects.filter(character=character, key="stealth").exists()
    assert ProficiencyMark.objects.get(character=character, key="arcana").at == stamp


@pytest.mark.django_db
@pytest.mark.story("U324")
def test_bad_input_is_400(url, character, login, player):
    client = login(player)
    response = client.post(url, {"skill_stealth": "none", "skill_stealth_note": "x"}, **HX)
    assert response.status_code == 400
    assert "Choose proficient or expertise to keep a note." in response.content.decode()
    assert client.post(url, {"save_wisdom": "expertise"}, **HX).status_code == 400
    assert not ProficiencyMark.objects.filter(character=character).exists()


@pytest.mark.django_db
@pytest.mark.story("U324")
def test_modal_shows_auto_sources(club, url, character, login, player):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    OptionFeature.objects.create(
        club=club, character_class=cls, name="Saves", level=1, grants_saves=["strength"]
    )
    character.class_option = cls
    character.save()
    html = login(player).get(url, **HX).content.decode()
    assert "Already from: Saves" in html


@pytest.mark.django_db
@pytest.mark.story("U324")
def test_plain_get_redirects(url, login, player):
    assert login(player).get(url).status_code == 302
