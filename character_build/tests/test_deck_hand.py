"""Tests for the hand of option cards on the pick page."""

from unittest.mock import patch

import pytest
from django.urls import reverse
from django.utils import timezone

from character_build import choices, views_choices
from character_build.models import CharacterChoice, CharacterChoiceChange
from character_build.tests import effect_factories as factories
from character_build.tests.test_mastery_choice import mastery as mastery  # noqa: F401
from character_build.tests.test_mastery_choice import weapon
from character_build.tests.test_numbers import hero  # noqa: F401
from character_options import rules
from character_options.models import CharacterClass, OptionFeature

pytestmark = pytest.mark.django_db

SKILLS = ["athletics", "history", "arcana", "stealth"]


def _save_all(character, skills, keys):
    """Save all picks for a character."""
    for slot, key in enumerate(keys):
        choices.record_pick(character, skills, slot, key, "", character.owner)


@pytest.fixture
def skills(club, character):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    feature = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Skills",
        level=1,
        choice_kind="skill",
        choice_count=3,
        choice_from=SKILLS,
    )
    character.class_option = cls
    character.level = 1
    character.save()
    return feature


@pytest.fixture
def one_pick(club, character):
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
    character.save()
    return feature


def _u(name, club, character, *args):
    return reverse(f"character_build:{name}", args=[club.slug, character.pk, *args])


def _field(feature, slot=0):
    return f"pick-{feature.pk}-{slot}-value"


def _pick_url(club, character, feature):
    return _u("choices_pick", club, character, feature.pk)


@pytest.mark.story("U940")
def test_hand_shows_one_card_for_each_option(club, character, player, login, one_pick):
    resp = login(player).get(_pick_url(club, character, one_pick))
    html = resp.content.decode()
    assert html.count('class="wm-option-card"') == 2
    assert 'type="radio"' in html and 'type="checkbox"' not in html
    assert "Athletics" in html and "History" in html
    assert "Choice 1 of 1" in html and "Training" in html
    assert "Tap a card to pick it. Tap another to change your mind." in html
    assert "Pick 1" in html and "wm-choice-progress" in html
    assert "choice_hand.js" in html


@pytest.mark.story("U940")
def test_hand_shows_good_first_pick_tag(club, character, player, login, one_pick):
    one_pick.recommended_pick = "Athletics"
    one_pick.save()
    html = login(player).get(_pick_url(club, character, one_pick)).content.decode()
    assert html.count("Good first pick") == 1


@pytest.mark.story("U940")
def test_one_pick_saves_and_redirects_to_deck(club, character, player, login, one_pick):
    resp = login(player).post(
        _pick_url(club, character, one_pick),
        {_field(one_pick): "history", f"pick-{one_pick.pk}-0-note": "Library card"},
    )
    assert resp.status_code == 302
    assert resp.url == _u("choices_deck", club, character)
    pick = CharacterChoice.objects.get()
    assert (pick.skill, pick.note) == ("history", "Library card")


@pytest.mark.story("U941")
def test_several_open_slots_use_checkboxes(club, character, player, login, skills):
    html = login(player).get(_pick_url(club, character, skills)).content.decode()
    assert html.count('type="checkbox"') == 4
    assert 'data-pick-count="3"' in html
    assert "Pick 3" in html


@pytest.mark.story("U941")
def test_confirm_of_three_saves_three(club, character, player, login, skills):
    resp = login(player).post(
        _pick_url(club, character, skills),
        {_field(skills): ["athletics", "arcana", "stealth"], f"pick-{skills.pk}-0-note": "n"},
    )
    assert resp.status_code == 302
    assert resp.url == _u("choices_deck", club, character)
    rows = CharacterChoice.objects.order_by("slot")
    assert [(r.slot, r.skill, r.note) for r in rows] == [
        (0, "athletics", "n"),
        (1, "arcana", "n"),
        (2, "stealth", "n"),
    ]


@pytest.mark.story("U941")
def test_confirm_of_two_saves_two_and_counts_down(club, character, player, login, skills):
    client = login(player)
    url = _pick_url(club, character, skills)
    resp = client.post(url, {_field(skills): ["athletics", "history"]})
    assert resp.status_code == 302
    assert resp.url == url
    assert CharacterChoice.objects.count() == 2
    html = client.get(url).content.decode()
    assert "Pick 1 more" in html
    assert html.count('class="wm-option-card__input" type="radio"') == 2
    assert 'class="wm-option-card__input" type="checkbox"' not in html
    assert html.count(">Undo</button>") == 2
    assert f'name="{_field(skills, 2)}"' in html


@pytest.mark.story("U941")
def test_same_option_twice_saves_nothing(club, character, player, login, skills):
    resp = login(player).post(
        _pick_url(club, character, skills), {_field(skills): ["athletics", "athletics"]}
    )
    assert resp.status_code == 400
    assert 'role="alert"' in resp.content.decode()
    assert not CharacterChoice.objects.exists()


@pytest.mark.story("U941")
def test_more_ticks_than_slots_saves_nothing(club, character, player, login, one_pick):
    resp = login(player).post(
        _pick_url(club, character, one_pick), {_field(one_pick): ["athletics", "history"]}
    )
    assert resp.status_code == 400
    assert not CharacterChoice.objects.exists()


@pytest.mark.story("U941")
def test_already_picked_value_is_not_on_offer(club, character, player, login, skills):
    choices.record_pick(character, skills, 0, "athletics", "", None)
    resp = login(player).post(_pick_url(club, character, skills), {_field(skills, 1): "athletics"})
    assert resp.status_code == 400
    assert CharacterChoice.objects.count() == 1


@pytest.mark.story("U941")
def test_no_tick_is_refused(club, character, player, login, skills):
    resp = login(player).post(_pick_url(club, character, skills), {})
    assert resp.status_code == 400
    assert "Pick a card first." in resp.content.decode()


@pytest.mark.story("U941")
def test_refused_second_pick_rolls_back_the_first(club, character, player, login, skills):
    real = choices.record_pick
    calls = []

    def flaky(*args, **kwargs):
        calls.append(args[2])
        if len(calls) == 2:
            raise choices.ValidationError("Not that one.")
        return real(*args, **kwargs)

    with patch("character_build.views_deck.choices.record_pick", flaky):
        resp = login(player).post(
            _pick_url(club, character, skills), {_field(skills): ["athletics", "history"]}
        )
    assert resp.status_code == 400
    assert "Not that one." in resp.content.decode()
    assert not CharacterChoice.objects.exists()


@pytest.mark.story("U941")
def test_stale_slot_is_409(club, character, player, login, skills):
    choices.record_pick(character, skills, 0, "athletics", "", None)
    resp = login(player).post(_pick_url(club, character, skills), {_field(skills, 0): "history"})
    assert resp.status_code == 409
    assert "already made" in resp.content.decode()
    assert CharacterChoice.objects.count() == 1


@pytest.mark.story("U940")
def test_long_note_is_refused(club, character, player, login, one_pick):
    resp = login(player).post(
        _pick_url(club, character, one_pick),
        {_field(one_pick): "history", f"pick-{one_pick.pk}-0-note": "x" * (rules.NOTE_MAX + 1)},
    )
    assert resp.status_code == 400
    assert not CharacterChoice.objects.exists()


@pytest.mark.story("U940")
def test_preview_post_returns_the_hand(club, character, player, login, one_pick):
    resp = login(player).post(
        _pick_url(club, character, one_pick),
        {"preview": f"{one_pick.pk}-0", _field(one_pick): "history"},
    )
    assert resp.status_code == 200
    assert "checked" in resp.content.decode()
    assert not CharacterChoice.objects.exists()


@pytest.mark.story("U940")
def test_parts_option_asks_for_parts_then_saves(club, hero, player, login):  # noqa: F811
    asi = factories.asi_feat(club)
    factories.tough(club)
    feature = hero.slot_feature
    url = _pick_url(club, hero, feature)
    client = login(player)
    resp = client.post(url, {_field(feature): str(asi.pk)})
    assert resp.status_code == 400
    html = resp.content.decode()
    assert "Choose every part, then confirm." in html
    assert "Part 1 of 2" in html and "Part 2 of 2" in html
    assert not CharacterChoice.objects.exists()
    preview = client.post(url, {"preview": f"{feature.pk}-0", _field(feature): str(asi.pk)})
    assert preview.status_code == 200
    assert "Choose both parts to see the result" in preview.content.decode()
    name = f"pick-{feature.pk}-0-part-"
    parts = {}
    for row in resp.context["blocks"][0]["parts_form"].rows:
        parts[row["name"]] = "strength" if row["name"].endswith("-0") else "dexterity"
    assert all(k.startswith(name) for k in parts)
    done = client.post(
        url, {_field(feature): str(asi.pk), f"pick-{feature.pk}-0-parts-for": str(asi.pk), **parts}
    )
    assert done.status_code == 302
    assert CharacterChoice.objects.get().feat == asi


@pytest.mark.story("U940")
def test_undo_chip_returns_to_the_card(club, character, player, login, skills):
    choices.record_pick(character, skills, 0, "athletics", "", character.owner)
    client = login(player)
    html = client.get(_pick_url(club, character, skills)).content.decode()
    clear_url = _u("choice_clear", club, character, skills.pk, 0)
    assert clear_url in html and 'name="back" value="deck"' in html
    resp = client.post(clear_url, {"back": "deck"})
    assert resp.status_code == 302
    assert resp.url == _u("choices_card", club, character, skills.pk)
    assert not CharacterChoice.objects.exists()


@pytest.mark.story("U940")
def test_mastery_with_few_weapons_uses_the_hand(
    club,
    character,
    mastery,  # noqa: F811
    player,
    login,
):
    weapons = [weapon(club, "Mace", "simple_melee"), weapon(club, "Longsword")]
    html = login(player).get(_pick_url(club, character, mastery)).content.decode()
    assert 'type="checkbox"' in html and "Mace" in html and "Longsword" in html
    resp = login(player).post(
        _pick_url(club, character, mastery), {_field(mastery): [str(w.pk) for w in weapons]}
    )
    assert resp.status_code == 302
    assert CharacterChoice.objects.count() == 2


@pytest.mark.story("U942")
def test_more_than_eight_options_show_stacks(club, character, player, login, skills):
    skills.choice_from = []
    skills.save()
    html = login(player).get(_pick_url(club, character, skills)).content.decode()
    assert "wm-option-stack" in html
    assert "data-stack-search" in html


@pytest.mark.story("U940")
def test_dead_character_sees_reason_and_no_hand(club, character, player, login, one_pick):
    character.died_on = timezone.localdate()
    character.save()
    html = login(player).get(_pick_url(club, character, one_pick)).content.decode()
    assert "You cannot make choices now" in html
    assert "wm-option-hand" not in html
    assert views_choices.ALREADY_MADE not in html


@pytest.mark.django_db
@pytest.mark.story("U1063")
def test_change_of_several_picks_leaves_old_picks_without_confirm(
    club, character, player, login, skills
):
    _save_all(character, skills, ["athletics", "arcana", "stealth"])
    url = _pick_url(club, character, skills) + "?change=1"
    before = CharacterChoiceChange.objects.count()
    html = login(player).get(url).content.decode()
    for key in ("athletics", "arcana", "stealth"):
        assert "checked" in html.split(f'value="{key}"')[1].split(">")[0]
    assert {c.skill for c in CharacterChoice.objects.all()} == {"athletics", "arcana", "stealth"}
    assert CharacterChoiceChange.objects.count() == before


@pytest.mark.django_db
@pytest.mark.story("U1063")
def test_change_of_several_picks_writes_one_changed_line(club, character, player, login, skills):
    _save_all(character, skills, ["athletics", "arcana", "stealth"])
    first = CharacterChoice.objects.get(skill="athletics").chosen_at
    before = CharacterChoiceChange.objects.count()
    resp = login(player).post(
        _pick_url(club, character, skills),
        {"change": "1", _field(skills): ["athletics", "history", "stealth"]},
    )
    assert resp.status_code == 302
    assert {c.skill for c in CharacterChoice.objects.all()} == {"athletics", "history", "stealth"}
    assert CharacterChoice.objects.get(skill="athletics").chosen_at == first
    assert CharacterChoiceChange.objects.count() == before + 1
    row = CharacterChoiceChange.objects.get(action="changed")
    assert (row.old_value, row.new_value) == ("Arcana", "History")
    assert not CharacterChoiceChange.objects.filter(action="cleared").exists()


@pytest.mark.django_db
@pytest.mark.story("U1063")
def test_change_swap_and_wrong_count(club, character, player, login, skills):
    _save_all(character, skills, ["athletics", "arcana", "stealth"])
    before = CharacterChoiceChange.objects.count()
    url = _pick_url(club, character, skills)
    client = login(player)
    resp = client.post(url, {"change": "1", _field(skills): ["arcana", "athletics", "stealth"]})
    assert resp.status_code == 302
    assert CharacterChoiceChange.objects.count() == before
    resp = client.post(url, {"change": "1", _field(skills): ["arcana", "history"]})
    assert resp.status_code == 400
    assert CharacterChoiceChange.objects.count() == before
    assert CharacterChoice.objects.count() == 3


@pytest.mark.story("U1063")
def test_change_preview_keeps_saved_picks(club, character, player, login, skills):
    """Previewing a new set in change mode renders it without saving anything."""
    _save_all(character, skills, ["athletics", "arcana", "stealth"])
    resp = login(player).post(
        _pick_url(club, character, skills),
        {
            "change": "1",
            "preview": f"{skills.pk}-0",
            _field(skills): ["athletics", "history", "stealth"],
        },
    )
    assert resp.status_code == 200
    html = resp.content.decode()
    assert 'value="history" checked' in html
    rows = CharacterChoice.objects.order_by("slot")
    assert [(r.slot, r.skill) for r in rows] == [
        (0, "athletics"),
        (1, "arcana"),
        (2, "stealth"),
    ]


@pytest.mark.story("U1063")
def test_change_preview_wrong_feature_key_is_404(club, character, player, login, skills):
    _save_all(character, skills, ["athletics", "arcana", "stealth"])
    cls = CharacterClass.objects.create(club=club, name="Rogue")
    other = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Tool",
        level=1,
        choice_kind="skill",
        choice_count=1,
        choice_from=["athletics", "history"],
    )
    resp = login(player).post(
        _pick_url(club, character, skills),
        {
            "change": "1",
            "preview": f"{other.pk}-0",
            _field(skills): ["athletics", "history", "stealth"],
        },
    )
    assert resp.status_code == 404
