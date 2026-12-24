"""Every set-up step offers Skip for now and Finish later."""

import pytest
from django.template import Context, Template
from django.test import RequestFactory
from django.urls import reverse

from character_build.build import load_build
from character_options.models import CharacterClass, OptionFeature
from player_characters import setup

pytestmark = pytest.mark.django_db


@pytest.fixture
def new_character(club, character):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    feature = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Training",
        level=1,
        choice_kind="skill",
        choice_count=1,
        choice_from=["athletics", "history"],
    )
    character.class_option = cls
    character.level = 1
    character.setup_open = True
    character.save()
    character.feature = feature
    return character


def _u(name, club, character, *args):
    return reverse(f"character_build:{name}", args=[club.slug, character.pk, *args])


def _assert_pair(html, character):
    assert "Skip for now" in html
    assert "Finish later" in html
    assert setup.sheet_url(character) in html


@pytest.mark.story("U1065")
def test_every_setup_step_offers_skip_and_finish_later(club, player, login, new_character):
    client = login(player)
    character = new_character
    urls = [
        step.url.split("#")[0]
        for step in setup.steps(character, load_build(character))
        if step.key not in ("ready", "name")
    ]
    urls += [
        _u("choices_pick", club, character, character.feature.pk),
        _u("choices_done", club, character),
        _u("abilities", club, character),
    ]
    assert len(urls) >= 3
    for url in urls:
        resp = client.get(url, follow=True)
        assert resp.status_code == 200, url
        _assert_pair(resp.content.decode(), character)


@pytest.mark.story("U1065")
def test_hand_page_shows_the_pair(club, player, login, new_character):
    resp = login(player).get(_u("choices_pick", club, new_character, new_character.feature.pk))
    assert resp.context.get("hand")
    _assert_pair(resp.content.decode(), new_character)


@pytest.mark.story("U1065")
def test_no_pair_outside_setup(club, player, login, new_character):
    new_character.setup_open = False
    new_character.save(update_fields=["setup_open"])
    client = login(player)
    for url in (
        _u("choices_pick", club, new_character, new_character.feature.pk),
        _u("abilities", club, new_character),
    ):
        html = client.get(url).content.decode()
        assert "Skip for now" not in html
        assert "Finish later" not in html


@pytest.mark.story("U1065")
def test_setup_skip_tag_has_no_submit(club, player, new_character):
    request = RequestFactory().get("/")
    request.user = player
    template = Template("{% load setup_tags %}{% setup_skip character 'choices' %}")
    html = template.render(Context({"request": request, "character": new_character}))
    assert "Skip for now" in html and "Finish later" in html
    assert 'type="submit"' not in html
    new_character.setup_open = False
    assert not template.render(Context({"request": request, "character": new_character})).strip()
