"""The explain tag and the stat sentences (U987)."""

import re

import pytest
from django.template import Context, Template, TemplateSyntaxError
from django.test import override_settings
from django.urls import reverse

from core.stat_help import STAT_HELP

pytestmark = pytest.mark.story("U987")

KEYS = {
    "xp", "level", "ac", "hp", "ability_score", "ability_modifier", "saving_throw", "skill",
    "proficiency_bonus", "initiative", "passive_perception", "speed", "carrying_capacity",
}  # fmt: skip


def render(key):
    return Template('{% load explain %}{% explain "' + key + '" %}').render(Context({}))


def test_keys_are_the_agreed_thirteen():
    assert set(STAT_HELP) == KEYS


@pytest.mark.parametrize("key", sorted(KEYS))
def test_each_sentence_is_short_and_plain(key):
    label, sentence = STAT_HELP[key]
    assert label
    assert sentence.endswith(".")
    assert len(sentence.split()) <= 20


def test_tag_renders_a_named_button_and_a_hidden_bubble():
    html = render("ac")
    assert re.search(r'<button type="button" class="wm-explain no-print"', html)
    assert 'aria-label="What is AC?"' in html
    assert 'aria-expanded="false"' in html
    bubble_id = re.search(r'aria-controls="([^"]+)"', html).group(1)
    assert f'id="{bubble_id}" role="note" hidden' in html
    assert "Armor Class." in html


def test_two_uses_get_two_ids():
    ids = re.findall(r'aria-controls="([^"]+)"', render("ac") + render("ac"))
    assert len(set(ids)) == 2


@override_settings(DEBUG=True)
def test_unknown_key_raises_in_debug():
    with pytest.raises(TemplateSyntaxError):
        render("nope")


@override_settings(DEBUG=False)
def test_unknown_key_renders_nothing_otherwise():
    assert render("nope") == ""


def test_reference_page_shows_a_sample(login, site_admin):
    page = login(site_admin).get(reverse("site_design")).content.decode()
    assert 'id="component-explain"' in page
    assert 'class="wm-explain no-print"' in page


@pytest.mark.story("U1761")
def test_explain_note_renders_custom_label_and_sentence():
    html = Template('{% load explain %}{% explain_note "Wisdom" "Core Cleric Traits" %}').render(
        Context({})
    )
    assert 'aria-label="Where does the Wisdom save proficiency come from?"' in html
    assert "Proficient from Core Cleric Traits." in html
