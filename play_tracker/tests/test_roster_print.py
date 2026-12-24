"""The GM table roster prints on one page with empty boxes to write in."""

import re
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from play_sessions.models import PlaySession
from play_tracker.roster import GUEST_ROWS
from player_characters.models import Character

pytestmark = pytest.mark.django_db

CSS = Path(settings.BASE_DIR, "static/css/areas/roster.css").read_text()
PRINT_CSS = CSS[CSS.index("@media print") :]


@pytest.fixture
def session(club):
    return PlaySession.objects.create(club=club, title="Night", starts_at=timezone.now())


@pytest.mark.story("U1028")
def test_print_rules_are_landscape_black_on_white_and_8pt_or_more():
    assert re.search(r"@page roster \{[^}]*size: landscape", PRINT_CSS)
    assert "page: roster" in PRINT_CSS
    sizes = [float(n) for n in re.findall(r"font-size: ([\d.]+)pt", PRINT_CSS)]
    assert sizes and min(sizes) >= 8
    assert "background: white" in PRINT_CSS
    assert re.search(r"\.wm-roster \{[^}]*color: black", PRINT_CSS)


@pytest.mark.story("U1028")
def test_page_has_eight_characters_four_guest_rows_and_empty_boxes(
    login, game_master, club, session, player
):
    owner = Membership.objects.get(user=player, club=club)
    chars = [Character.objects.create(club=club, owner=owner, name=f"Hero{i}") for i in range(8)]
    ids = "&".join(f"characters={c.pk}" for c in chars)
    url = reverse("play_tracker:roster_paper", args=[club.slug]) + f"?{ids}"
    body = login(game_master).get(url).content.decode()
    rows = re.findall(r'<tr id="row-', body)
    assert len(rows) == 8 + GUEST_ROWS
    tbody = body.split("<tbody>")[1].split("</tbody>")[0]
    assert tbody.count("wm-stack-blank") == 4 * len(rows)
    assert "<input" not in tbody
    assert "data-wm-print" in body
    assert "css/print.css" in body
