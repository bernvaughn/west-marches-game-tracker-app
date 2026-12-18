"""Layout markup and CSS for the Characters by level card (U511)."""

import re

import pytest
from django.conf import settings
from django.urls import reverse

from accounts.models import Membership
from player_characters.models import Character

pytestmark = [pytest.mark.story("U511"), pytest.mark.django_db]


def test_levels_card_rows_have_separate_label_count_and_bar(client, club, player, login):
    owner = Membership.objects.get(user=player, club=club)
    Character.objects.create(club=club, owner=owner, name="A", level=3)
    Character.objects.create(club=club, owner=owner, name="B", level=3)
    Character.objects.create(club=club, owner=owner, name="C", level=2)

    resp = login(player).get(reverse("characters:stats", args=[club.slug]))

    assert resp.status_code == 200
    html = resp.content.decode()
    match = re.search(r'<ul class="list-unstyled wm-stats-levels">.*?</ul>', html, re.S)
    assert match
    card = match.group(0)
    assert '<span class="wm-stats-level-label">Level 3</span>' in card
    assert '<span class="wm-stats-level-count">2 characters</span>' in card
    assert 'class="wm-stats-bar"' in card
    assert "justify-content-between" not in card


def test_stats_bar_css_uses_theme_accent():
    css = (settings.BASE_DIR / "static/css/areas/characters.css").read_text()
    assert ".wm-stats-bar::-webkit-progress-value" in css
    assert ".wm-stats-bar::-moz-progress-bar" in css
    assert "accent-color: var(--wm-accent)" in css
