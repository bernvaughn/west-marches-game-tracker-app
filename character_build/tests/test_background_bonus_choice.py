# ruff: noqa: F811
"""The 2024 background ability bonus shows two plain choices."""

import pytest
from django.urls import reverse

from character_build.models import CharacterChoice
from character_build.tests import effect_factories as factories
from character_build.tests.test_numbers import hero  # noqa: F401
from character_options.models import OptionFeature
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features

STORY = "U2463"
pytestmark = [pytest.mark.django_db, pytest.mark.story(STORY)]


@pytest.fixture
def acolyte(club, hero):
    seed_default_options(club)
    seed_srd_features(club)
    feature = OptionFeature.objects.get(
        club=club, background__name="Acolyte", name="Ability Scores", edition="2024"
    )
    hero.background_option = feature.background
    hero.ability_method = "standard"
    hero.save()
    hero.bonus_feature = feature
    return hero


def _url(club, hero):
    return reverse("character_build:choices", kwargs={"club_slug": club.slug, "pk": hero.pk})


def _post(client, club, hero, data):
    prefix = f"pick-{hero.bonus_feature.pk}-0"
    body = {f"{prefix}-{k}": v for k, v in data.items()}
    body["action"] = "save"
    return client.post(_url(club, hero), body)


def test_card_shows_two_plain_choices(club, acolyte, player, login):
    html = login(player).get(_url(club, acolyte)).content.decode()
    assert "+2 to one and +1 to another" in html
    assert "+1 to all three" in html
    assert "First +1" not in html
    assert "Pick one ability twice" not in html
    assert html.count("at most +2 to one") == 0


def test_plus_two_and_plus_one_saves_same_parts(club, acolyte, player, login):
    resp = _post(
        login(player),
        club,
        acolyte,
        {"spread-e1": "two", "plus2-e1": "wisdom", "plus1-e1": "charisma"},
    )
    assert resp.status_code == 302
    assert CharacterChoice.objects.get().parts == {"e1": ["wisdom", "wisdom", "charisma"]}


def test_plus_one_to_all_three_saves_all_abilities(club, acolyte, player, login):
    resp = _post(login(player), club, acolyte, {"spread-e1": "three"})
    assert resp.status_code == 302
    assert CharacterChoice.objects.get().parts == {"e1": ["intelligence", "wisdom", "charisma"]}


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"spread-e1": "two"}, "Choose the ability that gets +2"),
        ({"spread-e1": "two", "plus2-e1": "wisdom"}, "Choose one more ability"),
        (
            {"spread-e1": "two", "plus2-e1": "wisdom", "plus1-e1": "wisdom"},
            "Choose one more ability",
        ),
    ],
)
def test_incomplete_choice_gives_one_message(club, acolyte, player, login, data, message):
    resp = _post(login(player), club, acolyte, data)
    assert resp.status_code == 400
    html = resp.content.decode()
    assert html.count(message) == 2  # the card and the hidden status text
    assert "Choose every part" not in html
    assert "+2 to</label>" in html
    assert not CharacterChoice.objects.exists()


def test_preview_shows_scores_for_both_choices(club, acolyte, player, login):
    client = login(player)
    for data in (
        {"spread-e1": "two", "plus2-e1": "wisdom", "plus1-e1": "charisma"},
        {"spread-e1": "three"},
    ):
        prefix = f"pick-{acolyte.bonus_feature.pk}-0"
        body = {f"{prefix}-{k}": v for k, v in data.items()}
        body["preview"] = f"{acolyte.bonus_feature.pk}-0"
        html = client.post(_url(club, acolyte), body).content.decode()
        assert "Wisdom:" in html
        assert "→" in html


def test_feat_raise_keeps_the_old_selects(club, hero, player, login):
    factories.asi_feat(club)
    html = login(player).get(_url(club, hero)).content.decode()
    assert "+2 to one and +1 to another" not in html
