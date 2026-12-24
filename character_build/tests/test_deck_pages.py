"""Tests for the deck pages: one choice card at a time."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from character_build import deck
from character_build.models import CharacterChoice, CharacterChoiceChange, DeferredChoice
from character_build.tests.test_deck_hand import one_pick  # noqa: F401
from character_options.models import CharacterClass, OptionFeature


@pytest.fixture
def setup(club, character):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    skills = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Skills",
        level=1,
        choice_kind="skill",
        choice_count=3,
        choice_from=["athletics", "history", "arcana", "stealth"],
        description="Pick three skills.",
    )
    other = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Other skills",
        level=2,
        choice_kind="skill",
        choice_count=1,
        choice_from=["athletics", "history"],
    )
    character.class_option = cls
    character.level = 2
    character.save()
    return {"skills": skills, "other": other}


def _u(name, club, character, *args):
    return reverse(f"character_build:{name}", args=[club.slug, character.pk, *args])


@pytest.mark.django_db
@pytest.mark.story("U937")
def test_deck_redirects_to_first_open_card(club, character, player, login, setup):
    resp = login(player).get(_u("choices_deck", club, character))
    assert resp.status_code == 302
    assert resp.url == _u("choices_card", club, character, setup["skills"].pk)


@pytest.mark.django_db
@pytest.mark.story("U937")
def test_deck_redirects_to_done_when_none_open(club, character, player, login):
    resp = login(player).get(_u("choices_deck", club, character))
    assert resp.status_code == 302
    assert resp.url == _u("choices_done", club, character)
    page = login(player).get(resp.url)
    assert page.status_code == 200
    assert "No choices are made yet." in page.content.decode()


@pytest.mark.django_db
@pytest.mark.story("U937")
def test_card_page(club, character, player, login, setup):
    url = _u("choices_card", club, character, setup["skills"].pk)
    client = login(player)
    html = client.get(url).content.decode()
    assert html.count("<h1") == 1
    assert html.count("btn btn-primary") == 1
    assert "1 of 2" in html
    assert "Chosen (0)" in html and "Decide later (0)" in html
    assert 'tabindex="-1"' in html
    assert "Pick 3" in html
    assert "<title>" in html and "Choice 1 of 2" in html
    assert client.get(url).content.decode().count("Pick 3") == html.count("Pick 3")
    assert reverse("character_build:choices", args=[club.slug, character.pk]) in html


@pytest.mark.django_db
@pytest.mark.story("U938")
def test_defer_and_restore(club, character, player, login, setup):
    url = _u("choices_card", club, character, setup["skills"].pk)
    client = login(player)
    resp = client.post(url, {"defer": "1"})
    assert resp.status_code == 302
    assert resp.url == _u("choices_deck", club, character)
    assert DeferredChoice.objects.filter(character=character).count() == 3
    cards = deck.build_deck(character)
    assert [c.state for c in cards] == ["open", "aside"]
    html = client.get(url).content.decode()
    assert "Put back" in html and "Decide later (1)" in html
    resp = client.post(url, {"restore": "1"})
    assert resp.status_code == 302
    assert not DeferredChoice.objects.exists()


@pytest.mark.django_db
@pytest.mark.story("U937")
def test_unknown_feature_is_404(club, character, player, login, setup):
    client = login(player)
    assert client.get(_u("choices_card", club, character, 999999)).status_code == 404
    assert client.get(_u("choices_pick", club, character, 999999)).status_code == 404


@pytest.mark.django_db
@pytest.mark.story("U937")
def test_post_without_pick_right_is_403(club, character, other_player, login, setup):
    client = login(other_player)
    url = _u("choices_card", club, character, setup["skills"].pk)
    assert client.post(url, {"defer": "1"}).status_code == 403
    assert client.post(_u("choices_pick", club, character, setup["skills"].pk)).status_code == 403


@pytest.mark.django_db
@pytest.mark.story("U937")
def test_dead_character_sees_reason_and_no_form(club, character, player, login, setup):
    character.died_on = timezone.localdate()
    character.save()
    client = login(player)
    for name in ("choices_card", "choices_pick"):
        resp = client.get(_u(name, club, character, setup["skills"].pk))
        assert resp.status_code == 200
        html = resp.content.decode()
        assert "You cannot make choices now" in html
        assert 'name="defer"' not in html and "wm-choices-form" not in html
    assert client.post(_u("choices_card", club, character, setup["skills"].pk)).status_code == 403


@pytest.mark.django_db
@pytest.mark.story("U937")
def test_pick_page_saves_and_redirects(club, character, player, login, setup):
    feature = setup["other"]
    url = _u("choices_pick", club, character, feature.pk)
    client = login(player)
    assert "Confirm" in client.get(url).content.decode()
    resp = client.post(url, {f"pick-{feature.pk}-0-value": "history"})
    assert resp.status_code == 302
    assert resp.url == _u("choices_deck", club, character)
    assert CharacterChoice.objects.get().skill == "history"


@pytest.mark.django_db
@pytest.mark.story("U937")
def test_pick_page_bad_value(club, character, player, login, setup):
    feature = setup["other"]
    url = _u("choices_pick", club, character, feature.pk)
    resp = login(player).post(url, {f"pick-{feature.pk}-0-value": "stealth"})
    assert resp.status_code == 400
    assert not CharacterChoice.objects.exists()


@pytest.mark.django_db
@pytest.mark.story("U937")
def test_pick_page_preview(club, character, player, login, setup):
    feature = setup["other"]
    url = _u("choices_pick", club, character, feature.pk)
    resp = login(player).post(
        url, {"preview": f"{feature.pk}-0", f"pick-{feature.pk}-0-value": "history"}
    )
    assert resp.status_code == 200
    assert not CharacterChoice.objects.exists()
    other = setup["skills"]
    resp = login(player).post(url, {"preview": f"{other.pk}-0"})
    assert resp.status_code == 404


@pytest.mark.django_db
@pytest.mark.story("U937")
def test_long_page_links_to_deck(club, character, player, login, setup):
    html = login(player).get(_u("choices", club, character)).content.decode()
    assert "One at a time" in html
    assert _u("choices_deck", club, character) in html


@pytest.fixture
def single_pick(one_pick):  # noqa: F811
    return one_pick


def _done_card(club, character, player, feature, key="history"):
    from character_build import choices

    membership = character.owner
    choices.record_pick(character, feature, 0, key, "", membership)


@pytest.mark.django_db
@pytest.mark.story("U1063")
def test_opening_change_writes_nothing(club, character, player, login, single_pick):
    _done_card(club, character, player, single_pick)
    card_url = _u("choices_card", club, character, single_pick.pk)
    pick_url = _u("choices_pick", club, character, single_pick.pk)
    client = login(player)
    html = client.get(card_url).content.decode()
    assert f"{pick_url}?change=1" in html
    resp = client.post(card_url, {"change": "1"})
    assert resp.status_code == 302
    assert resp.url == f"{pick_url}?change=1"
    html = client.get(resp.url).content.decode()
    assert 'name="change" value="1"' in html
    assert "checked" in html.split('value="history"')[1].split(">")[0]
    client.get(card_url)
    client.get(_u("choices_done", club, character))
    assert CharacterChoice.objects.get().skill == "history"
    assert CharacterChoiceChange.objects.count() == 1


@pytest.mark.django_db
@pytest.mark.story("U1063")
def test_confirming_a_change_writes_one_changed_line(club, character, player, login, single_pick):
    _done_card(club, character, player, single_pick)
    pick_url = _u("choices_pick", club, character, single_pick.pk)
    resp = login(player).post(
        pick_url, {"change": "1", f"pick-{single_pick.pk}-0-value": "athletics"}
    )
    assert resp.status_code == 302
    assert CharacterChoice.objects.get().skill == "athletics"
    assert not CharacterChoiceChange.objects.filter(action="cleared").exists()
    row = CharacterChoiceChange.objects.get(action="changed")
    assert row.old_value == "History"
    assert row.new_value == "Athletics"


@pytest.mark.django_db
@pytest.mark.story("U1063")
def test_change_is_refused_past_the_undo_window(
    club, character, player, game_master, login, single_pick
):
    _done_card(club, character, player, single_pick)
    CharacterChoice.objects.update(chosen_at=timezone.now() - timedelta(hours=25))
    card_url = _u("choices_card", club, character, single_pick.pk)
    client = login(player)
    assert "Change this pick" not in client.get(card_url).content.decode()
    pick_url = _u("choices_pick", club, character, single_pick.pk)
    assert client.get(f"{pick_url}?change=1").status_code == 403
    resp = client.post(pick_url, {"change": "1", f"pick-{single_pick.pk}-0-value": "athletics"})
    assert resp.status_code == 403
    assert CharacterChoice.objects.get().skill == "history"
    assert CharacterChoiceChange.objects.count() == 1
    assert "Change this pick" in login(game_master).get(card_url).content.decode()


@pytest.mark.django_db
@pytest.mark.story("U1063")
def test_dead_character_has_no_change_button(club, character, player, login, single_pick):
    _done_card(club, character, player, single_pick)
    character.died_on = timezone.localdate()
    character.save()
    client = login(player)
    card_url = _u("choices_card", club, character, single_pick.pk)
    assert "Change this pick" not in client.get(card_url).content.decode()
    pick_url = _u("choices_pick", club, character, single_pick.pk)
    assert client.get(f"{pick_url}?change=1").status_code == 403
    assert client.post(pick_url, {"change": "1"}).status_code == 403
