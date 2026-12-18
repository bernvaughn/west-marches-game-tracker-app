"""One look: achievement pages use the shared print button and empty panel."""

from datetime import date

import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db


@pytest.mark.story("U644")
def test_year_review_has_one_shared_print_button(club, player, character, login):
    url = reverse("achievements_year:detail", args=[club.slug, character.pk, date.today().year])
    html = login(player).get(url).content.decode()
    assert html.count("data-wm-print") == 1
    assert "wm-print-btn" in html


@pytest.mark.story("U660")
def test_sheet_card_empty_is_compact_panel(club, player, character, login):
    url = reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": character.pk})
    html = login(player).get(url).content.decode()
    assert "No achievements yet" in html
    assert "wm-empty--compact" in html
