"""Tests for the stacks on the pick page: groups, search box, Picked line, save and speed."""

import re

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from character_build import choices, option_cards
from character_build.models import CharacterChoice
from character_build.tests.test_deck_hand import (
    _field,
    _pick_url,
    skills,  # noqa: F401
)
from character_build.tests.test_mastery_choice import mastery as mastery  # noqa: F401
from character_build.tests.test_mastery_choice import weapon
from character_options import rules
from character_options.models import CharacterClass, Feat, OptionFeature

pytestmark = [pytest.mark.django_db, pytest.mark.story("U942")]


def _card(key, group):
    return option_cards.OptionCard(
        key=key,
        name=key,
        plain_line="",
        rule_label="",
        good_first_pick=False,
        is_srd=False,
        group=group,
        description="",
    )


def test_groups_follow_group_order_not_option_order():
    options = [
        _card("a", ("dexterity", "Dexterity")),
        _card("b", ("strength", "Strength")),
        _card("c", ("dexterity", "Dexterity")),
    ]
    result = option_cards.group_options("skill", options)
    assert [(k, [o.key for o in m]) for k, _label, m in result] == [
        ("strength", ["b"]),
        ("dexterity", ["a", "c"]),
    ]


@pytest.mark.parametrize("kind", ["tool", "subclass", "option"])
def test_kinds_without_groups_give_no_groups(kind):
    assert option_cards.group_options(kind, [_card("a", None)]) == []
    assert kind not in option_cards.GROUPS


def test_group_order_matches_the_rules():
    assert option_cards.GROUP_ORDER["feat"] == [k for k, _ in rules.FEAT_CATEGORIES]
    assert option_cards.GROUP_ORDER["skill"] == [k for k, _s, _l in rules.ABILITIES]


def _mastery_feature(mastery, character, count=3, simple=5, martial=7):
    character.level = 1
    character.save()
    mastery.level_table = {"columns": ["Masteries"], "rows": [{"level": 1, "values": [str(count)]}]}
    mastery.save()
    for i in range(simple):
        weapon(mastery.club, f"Simple {i:02d}", "simple_melee")
    for i in range(martial):
        weapon(mastery.club, f"Martial {i:02d}", "martial_melee")
    return mastery


def _page(login, player, club, character, feature):
    return login(player).get(_pick_url(club, character, feature)).content.decode()


def test_mastery_renders_two_stacks(club, character, player, login, mastery):  # noqa: F811
    _mastery_feature(mastery, character)
    html = _page(login, player, club, character, mastery)
    assert "wm-option-stack" not in html and "data-stack-bar" not in html
    assert "Simple, 5 weapons" in html and "Martial, 7 weapons" in html
    assert '<label for="stack-search" class="form-label">Search 12 weapons</label>' in html
    assert re.search(r"<div class=\"wm-stack-search\" data-stack-search hidden>", html)
    assert html.count("wm-stack-group__title") == 2
    assert 'id="stack-picked" class="wm-choice-picked" aria-live="polite"' in html
    assert html.index("Simple, 5") < html.index("Martial, 7")


def test_skill_stacks_are_by_ability(club, character, player, login, skills):  # noqa: F811
    skills.choice_from = []
    skills.save()
    html = _page(login, player, club, character, skills)
    assert "Search 18 skills" in html
    assert html.count("wm-stack-group__title") == 5
    assert html.index("Strength, 1 skill") < html.index("Dexterity, 3 skills")


@pytest.mark.story("U1094")
def test_skillful_shows_every_skill_under_five_headings(
    club,
    character,
    player,
    login,
    skills,  # noqa: F811
):
    skills.choice_from = []
    skills.save()
    html = _page(login, player, club, character, skills)
    assert html.count("data-stack-card ") == 18
    assert html.count("wm-stack-group__title") == 5
    assert "wm-option-stack" not in html


@pytest.mark.story("U1095")
def test_each_group_heading_names_the_group_and_count(
    club,
    character,
    player,
    login,
    mastery,  # noqa: F811
):
    _mastery_feature(mastery, character)
    html = _page(login, player, club, character, mastery)
    assert re.search(
        r'<h3 class="h6 wm-stack-group__title" id="stack-simple-title">Simple, 5 weapons</h3>',
        html,
    )
    assert 'aria-labelledby="stack-martial-title"' in html


def test_tools_are_one_searchable_list(club, character, player, login, skills):  # noqa: F811
    skills.choice_kind = "tool"
    skills.choice_from = [k for k, _label in rules.TOOLS][:10]
    skills.save()
    html = _page(login, player, club, character, skills)
    assert "data-stack-search" in html
    assert "wm-option-stack" not in html and "data-stack-bar" not in html
    assert "wm-stack-group__title" not in html
    assert html.count("data-stack-card ") == 10


def test_js_off_post_saves_picks_across_groups(club, character, player, login, mastery):  # noqa: F811
    _mastery_feature(mastery, character)
    url = _pick_url(club, character, mastery)
    keys = [
        a.key
        for a in choices.allowed_values(character, mastery, slot=0)
        if a.value.name[:3] in ("Sim", "Mar")
    ]
    pick = [keys[0], keys[1], keys[-1]]
    resp = login(player).post(url, {_field(mastery): pick})
    assert resp.status_code == 302
    assert CharacterChoice.objects.count() == 3


def test_bad_key_and_too_many_ticks_save_nothing(club, character, player, login, mastery):  # noqa: F811
    _mastery_feature(mastery, character)
    url = _pick_url(club, character, mastery)
    client = login(player)
    assert client.post(url, {_field(mastery): ["nope"]}).status_code == 400
    keys = [a.key for a in choices.allowed_values(character, mastery, slot=0)]
    assert client.post(url, {_field(mastery): keys[:4]}).status_code == 400
    assert not CharacterChoice.objects.exists()


def test_ticked_option_shows_in_picked_line_after_a_refused_post(
    club,
    character,
    player,
    login,
    mastery,  # noqa: F811
):
    _mastery_feature(mastery, character)
    keys = [a.key for a in choices.allowed_values(character, mastery, slot=0)]
    resp = login(player).post(_pick_url(club, character, mastery), {_field(mastery): keys[:4]})
    assert resp.status_code == 400
    html = resp.content.decode()
    assert "wm-badge--success" in html.split('id="stack-picked"')[1].split("</p>")[0]


def _feat_page(login, player, club, character, count):
    Feat.objects.filter(club=club).delete()
    for i in range(count):
        Feat.objects.create(
            club=club, name=f"Feat {i:03d}", category=["general", "origin"][i % 2], plain_line="x"
        )
    with CaptureQueriesContext(connection) as ctx:
        resp = login(player).get(_pick_url(club, character, _feat_feature(club, character)))
    assert resp.status_code == 200
    return resp.content.decode(), len(ctx)


def _feat_feature(club, character):
    cls = CharacterClass.objects.get_or_create(club=club, name="Fighter")[0]
    feature = OptionFeature.objects.get_or_create(
        club=club,
        character_class=cls,
        name="Boost",
        level=1,
        choice_kind="feat",
        choice_count=1,
    )[0]
    character.class_option = cls
    character.level = 1
    character.save()
    return feature


def test_feat_choice_query_count_does_not_grow(club, character, player, login):
    _feat_page(login, player, club, character, 10)
    html, small = _feat_page(login, player, club, character, 10)
    html, large = _feat_page(login, player, club, character, 75)
    assert html.count("data-stack-card ") == 75
    assert "Search 75 feats" in html
    assert large <= small + 2


def test_stack_count_uses_the_singular_for_one(club, character, player, login, skills):  # noqa: F811
    skills.choice_from = [
        "athletics",
        "acrobatics",
        "stealth",
        "arcana",
        "history",
        "investigation",
        "nature",
        "religion",
        "insight",
        "medicine",
    ]
    skills.save()
    html = _page(login, player, club, character, skills)
    assert "Strength, 1 skill" in html and "Strength, 1 skills" not in html
    assert "Dexterity, 2 skills" in html
    assert "1 skills" not in html
