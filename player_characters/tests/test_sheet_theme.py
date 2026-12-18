import re
from pathlib import Path

import pytest
from django.contrib.staticfiles import finders
from django.urls import reverse

from accounts.design_tokens import read_tokens
from accounts.models import Membership
from core.area_themes import area_theme_failures
from player_characters.models import Character

ROOT = ".wm-theme-sheet"
CSS = "css/areas/characters.css"


@pytest.fixture
def character(club, player):
    owner = Membership.objects.get(user=player, club=club)
    return Character.objects.create(club=club, owner=owner, name="Aria")


@pytest.mark.story("U620")
@pytest.mark.story("U622")
def test_theme_pairs_pass_in_light_and_dark():
    failures = area_theme_failures(
        "sheet", CSS, ROOT, site_light=read_tokens(), site_dark=read_tokens("dark")
    )
    assert failures == []


@pytest.mark.story("U620")
@pytest.mark.story("U621")
@pytest.mark.django_db
def test_sheet_carries_theme_root(club, player, character, login):
    resp = login(player).get(reverse("characters:detail", args=[club.slug, character.pk]))
    assert resp.status_code == 200
    html = resp.content.decode()
    assert "wm-sheet wm-sheet--page wm-themed wm-theme-sheet" in html
    assert "wm-portrait--lg" in html.split('class="wm-sheet-header"', 1)[1]


@pytest.mark.story("U620")
def test_colours_live_in_properties():
    text = Path(finders.find(CSS)).read_text(encoding="utf-8")
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"[^{}]*\.wm-theme-sheet\s*\{[^}]*\}", "", text)
    assert not re.findall(r"#[0-9a-fA-F]{3,8}\b|rgba?\(\s*\d", text)


@pytest.mark.story("U620")
@pytest.mark.django_db
def test_edit_form_is_not_themed(club, player, character, login):
    resp = login(player).get(reverse("characters:edit", args=[club.slug, character.pk]))
    assert resp.status_code == 200
    assert "wm-theme-sheet" not in resp.content.decode()
