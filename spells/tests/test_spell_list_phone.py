"""The spell lists are short on a phone: row limit, short row, nothing removed."""

import re

import pytest
from django.urls import reverse

from spells.models import Spell

pytestmark = [pytest.mark.django_db, pytest.mark.story("U904")]

PAGES = [
    ("spells:list", "player", "spells:detail"),
    ("spell_admin:list", "club_admin", "spell_admin:detail"),
]


def make_spells(club, n):
    return [Spell.objects.create(club=club, name=f"Spell {i:03d}", level=1) for i in range(n)]


def get(club, login, request, page, who):
    resp = login(request.getfixturevalue(who)).get(reverse(page, args=[club.slug]))
    assert resp.status_code == 200
    return resp.content.decode()


@pytest.mark.parametrize(("page", "who", "detail"), PAGES)
def test_phone_markup(page, who, detail, club, login, request):
    spells = make_spells(club, 16)
    html = get(club, login, request, page, who)
    assert '<tbody data-wm-phone-limit="15" data-wm-phone-noun="spells">' in html
    assert "<th>School</th>" in html
    assert '<th class="wm-col-optional">Marks</th>' in html
    assert '<th class="wm-col-optional">Classes</th>' in html
    href = reverse(detail, args=[club.slug, spells[0].pk])
    assert f'<a href="{href}" class="wm-cell-link">' in html
    # The limit hides rows on a phone; it does not remove them.
    assert len(re.findall(r'class="wm-cell-link"', html)) == 16


@pytest.mark.parametrize(("page", "who", "detail"), PAGES)
def test_pager_and_actions_stay(page, who, detail, club, login, request):
    make_spells(club, 101)
    html = get(club, login, request, page, who)
    assert "?page=2" in html
    if page == "spell_admin:list":
        assert html.count("Edit Spell") >= 100
        assert "Turn off" in html
