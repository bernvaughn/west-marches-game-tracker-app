"""Tests for the rows of the Features tab: level badge, pips, chips and print copies."""

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from character_build.models import CharacterChoice
from character_options.models import CharacterClass, OptionFeature

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1651")]


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


@pytest.fixture
def hero(character, fighter):
    character.class_option = fighter
    character.level = 5
    character.save()
    return character


def _feature(club, fighter, **kwargs):
    kwargs.setdefault("level", 1)
    return OptionFeature.objects.create(club=club, character_class=fighter, **kwargs)


def _sheet(hero, club, login, player):
    url = reverse("characters:detail", args=[club.slug, hero.pk]) + "?tab=features"
    response = login(player).get(url)
    assert response.status_code == 200
    return BeautifulSoup(response.content, "html.parser")


@pytest.fixture
def rows(club, fighter, hero, login, player):
    _feature(
        club,
        fighter,
        name="Second Wind",
        uses_kind="fixed",
        uses_count=2,
        recharge="short",
        description="Heal yourself.",
    )
    _feature(club, fighter, name="Lots", uses_kind="fixed", uses_count=12, recharge="long")
    skills = _feature(
        club,
        fighter,
        name="Skill Training",
        choice_kind="skill",
        choice_count=2,
        choice_from=["athletics", "history"],
    )
    CharacterChoice.objects.create(character=hero, feature=skills, slot=0, skill="history")
    return _sheet(hero, club, login, player)


def _row(sheet, name):
    return sheet.select_one(f".wm-build-feature:-soup-contains('{name}')")


def test_groups_come_first_with_counts(rows):
    titles = [h.get_text(" ", strip=True) for h in rows.select("h3.wm-build-group-title")]
    assert titles == ["Use at the table (2)", "Your choices (1)"]


def test_uses_show_as_pips_up_to_ten(rows):
    summary = _row(rows, "Second Wind").select_one("summary")
    assert len(summary.select(".wm-pip")) == 2
    assert "2 uses" in summary.select_one(".visually-hidden").get_text()
    lots = _row(rows, "Lots").select_one("summary")
    assert lots.select(".wm-pip") == []
    assert lots.select_one(".wm-badge") is not None


def test_pick_is_a_chip_and_empty_slot_is_a_badge(rows):
    summary = _row(rows, "Skill Training").select_one("summary")
    assert "History" in summary.select_one(".wm-build-pick").get_text()
    assert "Not chosen yet" in summary.select_one(".wm-badge--warning").get_text()


def test_choose_now_link_is_in_the_body_not_the_summary(rows):
    row = _row(rows, "Skill Training")
    assert row.select_one("summary a") is None
    link = row.select_one(".wm-build-body a")
    assert link.get_text(strip=True) == "Choose now"
    assert link["href"]


def test_description_prints_and_row_is_not_hidden_in_print(rows):
    row = _row(rows, "Second Wind")
    assert row.select_one("details.wm-build-row")["class"] == ["wm-build-row"]
    assert "Heal yourself." in row.select_one(".wm-build-print-only").get_text()
    assert "no-print" not in " ".join(row.parent.parent.get("class", []))
