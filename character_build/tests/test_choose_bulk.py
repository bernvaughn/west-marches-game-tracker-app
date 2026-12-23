"""Tests for saving all level choices at once and deciding some later."""

import pytest
from django.urls import reverse
from django.utils import timezone

from character_build import build
from character_build.models import CharacterChoice, CharacterChoiceChange, DeferredChoice
from character_options.models import CharacterClass, Feat, FeatureOption, OptionFeature, Subclass


@pytest.fixture
def setup(club, character):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    skills = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Skills",
        level=1,
        choice_kind="skill",
        choice_count=2,
        choice_from=["athletics", "history", "arcana"],
        description="Pick two skills.",
    )
    arch = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Archetype",
        level=3,
        choice_kind="subclass",
        choice_count=1,
    )
    feat_feature = OptionFeature.objects.create(
        club=club, character_class=cls, name="Boost", level=4, choice_kind="feat", choice_count=1
    )
    Feat.objects.create(club=club, name="Tough", category="general")
    champ = Subclass.objects.create(club=club, character_class=cls, name="Champion")
    style = OptionFeature.objects.create(
        club=club, subclass=champ, name="Style", level=3, choice_kind="option", choice_count=1
    )
    FeatureOption.objects.create(feature=style, name="Archery")
    OptionFeature.objects.create(club=club, subclass=champ, name="Crit", level=3)
    character.class_option = cls
    character.level = 4
    character.save()
    return {"cls": cls, "skills": skills, "arch": arch, "feat": feat_feature, "champ": champ}


def _url(club, character):
    return reverse("character_build:choices", kwargs={"club_slug": club.slug, "pk": character.pk})


def _p(feature, slot):
    return f"pick-{feature.pk}-{slot}"


@pytest.mark.django_db
@pytest.mark.story("U363")
def test_one_bad_card_others_save(club, character, player, login, setup):
    skills, feat = setup["skills"], setup["feat"]
    data = {
        f"{_p(skills, 0)}-value": "history",
        f"{_p(skills, 1)}-value": "history",
        f"{_p(feat, 0)}-value": str(Feat.objects.get().pk),
    }
    resp = login(player).post(_url(club, character), data)
    html = resp.content.decode()
    assert resp.status_code == 400
    assert CharacterChoice.objects.count() == 2
    assert html.count('id="slot-') >= 1
    assert html.count('-errors" role="alert"') + html.count('role="alert" id="slot-') == 1
    assert f'id="slot-{skills.pk}-1-errors"' in html


@pytest.mark.django_db
@pytest.mark.story("U363")
def test_empty_cards_stay_pending(club, character, player, login, setup):
    skills = setup["skills"]
    client = login(player)
    resp = client.post(_url(club, character), {f"{_p(skills, 0)}-note": "later"}, follow=True)
    assert resp.redirect_chain[0][1] == 302
    assert not CharacterChoice.objects.exists()
    assert "Nothing to save" in resp.content.decode()


@pytest.mark.django_db
@pytest.mark.story("U363")
def test_page_is_one_form_without_required(club, character, player, login, setup):
    html = login(player).get(_url(club, character)).content.decode()
    assert html.count('class="wm-choices-form"') == 1
    assert "required" not in html.split('class="wm-choices-form"')[1].split("</form>")[0]
    first = html.index('name="action" value="save"')
    assert first < html.index('type="submit" name="defer"')


@pytest.mark.django_db
@pytest.mark.story("U363")
def test_made_slot_gives_409(club, character, player, login, setup):
    skills = setup["skills"]
    client = login(player)
    client.post(_url(club, character), {f"{_p(skills, 0)}-value": "history"})
    resp = client.post(_url(club, character), {f"{_p(skills, 0)}-value": "athletics"})
    assert resp.status_code == 409
    assert CharacterChoice.objects.get().skill == "history"


@pytest.mark.django_db
@pytest.mark.story("U364")
def test_decide_later_and_put_back(club, character, player, login, setup):
    skills, feat = setup["skills"], setup["feat"]
    client = login(player)
    before = build.load_build(character).slots
    resp = client.post(
        _url(club, character),
        {"defer": f"{feat.pk}-0", f"{_p(skills, 0)}-value": "arcana"},
    )
    html = resp.content.decode()
    assert resp.status_code == 200
    assert DeferredChoice.objects.count() == 1
    assert "Waiting" in html and "checked" in html
    assert not CharacterChoiceChange.objects.exists()
    assert len(build.load_build(character).slots) == len(before)
    resp = client.post(_url(club, character), {"restore": f"{feat.pk}-0"})
    assert resp.status_code == 200
    assert not DeferredChoice.objects.exists()
    assert 'id="choices-waiting"' not in resp.content.decode()


@pytest.mark.django_db
@pytest.mark.story("U364")
def test_pick_waiting_card_with_save(club, character, player, login, setup):
    skills = setup["skills"]
    client = login(player)
    client.post(_url(club, character), {"defer": f"{skills.pk}-0"})
    resp = client.post(_url(club, character), {f"{_p(skills, 0)}-value": "history"})
    assert resp.status_code == 302
    assert CharacterChoice.objects.get().skill == "history"
    assert not DeferredChoice.objects.exists()


@pytest.mark.django_db
@pytest.mark.story("U364")
def test_defer_errors(club, other_club, character, player, game_master, login, setup):
    skills = setup["skills"]
    client = login(player)
    assert client.post(_url(club, character), {"defer": "abc"}).status_code == 400
    client.post(_url(club, character), {f"{_p(skills, 0)}-value": "history"})
    assert client.post(_url(club, character), {"defer": f"{skills.pk}-0"}).status_code == 404
    ocls = CharacterClass.objects.create(club=other_club, name="Rogue")
    other = OptionFeature.objects.create(
        club=other_club, character_class=ocls, name="Other", level=1
    )
    assert client.post(_url(club, character), {"defer": f"{other.pk}-0"}).status_code == 404
    assert (
        login(game_master).post(_url(club, character), {"defer": f"{skills.pk}-1"}).status_code
        == 200
    )
    character.archived_at = timezone.now()
    character.save()
    assert login(player).post(_url(club, character), {"defer": f"{skills.pk}-1"}).status_code == 403


@pytest.mark.django_db
@pytest.mark.story("U990")
def test_bad_defer_says_what_to_do(club, character, player, login, setup):
    resp = login(player).post(_url(club, character), {"defer": "abc"})
    assert resp.status_code == 400
    assert "That choice was not found." in resp.content.decode()
