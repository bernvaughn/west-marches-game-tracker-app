"""Tests for the SRD mark in the choices-page pickers."""

import pytest

from character_build.tests.test_choose import _url, setup  # noqa: F401
from character_options.models import Feat, Subclass

pytestmark = [pytest.mark.django_db, pytest.mark.story("U712")]


def test_subclass_radio_shows_badge_only_for_srd(club, character, player, login, setup):  # noqa: F811
    Subclass.objects.filter(pk=setup["champ"].pk).update(is_srd=True)
    Subclass.objects.create(club=club, character_class=setup["cls"], name="Homebrew Path")
    html = login(player).get(_url(club, character)).content.decode()
    assert html.count(">SRD<") == 1
    assert "Champion" in html and "Homebrew Path" in html


def test_feat_select_marks_srd_feat_only(club, character, player, login, setup):  # noqa: F811
    Feat.objects.filter(name="Tough").update(is_srd=True)
    Feat.objects.create(club=club, name="Lucky", category="general")
    html = login(player).get(_url(club, character)).content.decode()
    assert "(SRD)" in html
    assert html.count("(SRD)") == 1
