"""The explain control on the play copy page and the table sheet."""

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from accounts.models import Membership
from play_tracker.tests import factories

pytestmark = [pytest.mark.django_db, pytest.mark.story("U987")]

LABELS = [
    "AC",
    "Initiative",
    "Passive Perception",
    "Speed",
    "Ability score",
    "HP",
    "Saving throw",
    "Skill",
]


def _controls(html):
    return [b["aria-label"] for b in html.select("button[data-wm-explain]")]


def _check(html):
    controls = _controls(html)
    for label in LABELS:
        assert controls.count(f"What is {label}?") == 1, label
    for button in html.select("button[data-wm-explain]"):
        assert button.find_parent(class_="no-print") is not None


def test_play_copy_has_one_control_per_stat_group(login, club, player):
    wiz = factories.wizard(club, Membership.objects.get(user=player, club=club))
    copy = factories.make_play_copy(wiz)
    path = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    response = login(player).get(path)
    assert response.status_code == 200
    html = BeautifulSoup(response.content, "html.parser")
    _check(html)
    for dt in html.select("dt"):
        assert not (dt.find("abbr") and dt.select("[data-wm-explain]"))


def test_table_sheet_has_the_same_controls(login, club, player, character):
    path = reverse("play_tracker:table_sheet", args=[club.slug, character.pk])
    response = login(player).get(path)
    assert response.status_code == 200
    _check(BeautifulSoup(response.content, "html.parser"))
