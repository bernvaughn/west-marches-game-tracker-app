"""Tests for correcting a pick and the choices history page."""

import pytest
from django.urls import reverse

from accounts.models import Membership, User
from character_build import choices
from character_build.models import CharacterChoice, CharacterChoiceChange
from character_options.models import CharacterClass, OptionFeature


@pytest.fixture
def skills(club, character):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    character.class_option = cls
    character.level = 5
    character.save()
    return OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Skills",
        choice_kind="skill",
        choice_count=2,
        choice_from=["athletics", "history", "arcana"],
    )


def _url(name, club, character, *extra):
    return reverse(f"character_build:{name}", args=[club.slug, character.pk, *extra])


@pytest.mark.django_db
@pytest.mark.story("U330")
def test_gm_changes_and_clears_and_history_lists_both(club, character, game_master, login, skills):
    gm = Membership.objects.get(user=game_master, club=club)
    choices.record_pick(character, skills, 0, "history", "", gm)
    client = login(game_master)
    resp = client.post(
        _url("choice_change", club, character, skills.pk, 0), {"value": "athletics", "note": "fix"}
    )
    assert resp.status_code == 302
    resp = client.post(_url("choice_clear", club, character, skills.pk, 0))
    assert resp.status_code == 302
    actions = list(CharacterChoiceChange.objects.values_list("action", flat=True))
    assert actions == ["cleared", "changed", "made"]
    page = client.get(_url("choices_history", club, character))
    body = page.content.decode()
    assert page.status_code == 200
    assert "Cleared" in body and "Changed" in body
    assert "GM" in body and "History" in body and "Athletics" in body
    assert "Change" in body


@pytest.mark.django_db
@pytest.mark.story("U330")
def test_owner_reads_but_cannot_change(club, character, player, login, skills):
    choices.record_pick(character, skills, 0, "history", "", None)
    client = login(player)
    page = client.get(_url("choices_history", club, character))
    body = page.content.decode()
    assert page.status_code == 200
    assert "History" in body
    assert "choice_change" not in body and "/change/" not in body and "/clear/" not in body
    for name, data in (("choice_change", {"value": "athletics"}), ("choice_clear", {})):
        assert client.post(_url(name, club, character, skills.pk, 0), data).status_code == 403
    assert CharacterChoice.objects.get().skill == "history"
    assert CharacterChoiceChange.objects.count() == 1


@pytest.mark.django_db
@pytest.mark.story("U330")
def test_inactive_pick_is_marked_and_can_be_cleared(club, character, game_master, login, skills):
    choices.record_pick(character, skills, 0, "history", "", None)
    character.level = 5
    skills.level = 9
    skills.save()
    client = login(game_master)
    body = client.get(_url("choices_history", club, character)).content.decode()
    assert "Not active at this level" in body
    assert f"/{skills.pk}/0/clear/" in body
    assert f"/{skills.pk}/0/change/" not in body
    assert client.post(_url("choice_clear", club, character, skills.pk, 0)).status_code == 302
    assert not CharacterChoice.objects.exists()


@pytest.mark.django_db
@pytest.mark.story("U330")
def test_club_scoping(club, other_club, character, skills, login):
    other_gm = User.objects.create_user("ogm@example.com", password="x")
    Membership.objects.create(user=other_gm, club=other_club, is_game_master=True)
    client = login(other_gm)
    assert client.get(_url("choices_history", club, character)).status_code in (403, 404)
    resp = client.post(_url("choice_clear", club, character, skills.pk, 0))
    assert resp.status_code in (403, 404)


@pytest.mark.django_db
@pytest.mark.story("U330")
def test_feature_from_other_club_is_404(club, other_club, character, game_master, login):
    foreign_class = CharacterClass.objects.create(club=other_club, name="Rogue")
    foreign = OptionFeature.objects.create(
        club=other_club, character_class=foreign_class, name="X", choice_kind="skill"
    )
    resp = login(game_master).post(_url("choice_clear", club, character, foreign.pk, 0))
    assert resp.status_code == 404


@pytest.mark.django_db
@pytest.mark.story("U335")
def test_sheet_menu_links_to_page(club, character, player, game_master, login):
    for user in (player, game_master):
        body = login(user).get(reverse("characters:detail", args=[club.slug, character.pk]))
        assert _url("choices_history", club, character) in body.content.decode()
