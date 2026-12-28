"""The SRD mark on spells in Choose spells, the sheet and spell detail."""

import pytest
from django.template.loader import render_to_string
from django.urls import reverse

from accounts.models import Membership
from spells.models import Spell
from spells.tests import factories
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.django_db, pytest.mark.story("U880")]

MARK = '<span class="wm-badge wm-badge--info">SRD</span>'
EDITED = '<span class="wm-badge wm-badge--info">SRD, edited</span>'


def _summary(spell, **extra):
    return render_to_string("spells/_spell_summary.html", {"spell": spell, **extra})


def test_summary_marks_srd_edited_and_club_spells(club):
    srd = Spell.objects.create(club=club, name="A", level=1, is_srd=True)
    edited = Spell.objects.create(club=club, name="B", level=1, is_srd=True, srd_edited=True)
    mine = Spell.objects.create(club=club, name="C", level=1)
    assert _summary(srd).count(MARK) == 1
    assert _summary(edited).count(EDITED) == 1 and MARK not in _summary(edited)
    assert "wm-badge--info" not in _summary(mine)
    assert "wm-badge--info" not in _summary(srd, hide_srd=True)


def test_choose_spells_card_shows_mark_once(club, player, login):
    owner = Membership.objects.get(user=player, club=club)
    cls = factories.wizard_class(club)
    character = factories.caster(club, owner, [(cls, 3)], intelligence=16)
    srd = Spell.objects.create(club=club, name="Shield", level=1, edition="2024", is_srd=True)
    mine = Spell.objects.create(club=club, name="Zing", level=1, edition="2024")
    srd.classes.add(cls)
    mine.classes.add(cls)
    url = reverse("spells:choose", args=[club.slug, character.pk])
    html = strip_tokens(login(player).get(url).content.decode())
    assert html.count(MARK) == 1
    assert html.index("Shield") < html.index(MARK) < html.index("Zing")


def test_spell_detail_shows_mark_once(club, player, login):
    spell = Spell.objects.create(club=club, name="Zap", level=1, is_srd=True)
    html = login(player).get(reverse("spells:detail", args=[club.slug, spell.pk])).content.decode()
    assert html.count(MARK) == 1
