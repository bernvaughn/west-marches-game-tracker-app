"""The Double-sided tick box on the table sheets page and the page count of a sheet."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from play_tracker import printing
from play_tracker.forms_table_sheets import TableSheetsForm
from play_tracker.tests import factories
from play_tracker.tracker import tracker_for
from player_characters.models import Character
from spells.models import CharacterSpell, Spell

pytestmark = [pytest.mark.story("U1041"), pytest.mark.django_db]

BLANK = 'class="wm-ts-blank"'


def _hero(club, user, name):
    return Character.objects.create(
        club=club, owner=Membership.objects.get(user=user, club=club), name=name
    )


def _choose_spell(club, hero):
    spell = Spell.objects.create(club=club, name="Chosen spell", level=1)
    CharacterSpell.objects.create(
        character=hero, spell=spell, source_key=f"class-{hero.class_option_id}", list="spell"
    )


def _pages(club, *chars, double=True):
    url = reverse("play_tracker:table_sheets_print", args=[club.slug])
    q = "&".join(f"characters={c.pk}" for c in chars) + ("&double_sided=on" if double else "")
    return url + "?" + q


def _picker(club):
    return reverse("play_tracker:table_sheets", args=[club.slug])


def test_form_field_is_off_by_default():
    assert TableSheetsForm(queryset=Character.objects.none()).fields["double_sided"].initial is None


def test_picker_box_unticked_then_remembers_choice(login, club, game_master):
    a = _hero(club, game_master, "Alpha")
    client = login(game_master)
    box = 'name="double_sided" id="ts-double-sided"'
    body = client.get(_picker(club)).content.decode()
    assert box in body and "ts-double-sided" in body
    assert f"{box} checked" not in body
    client.get(_pages(club, a, double=True))
    assert f"{box} checked" in client.get(_picker(club)).content.decode()
    client.get(_pages(club, a, double=False))
    assert f"{box} checked" not in client.get(_picker(club)).content.decode()


def test_post_stamp_does_not_change_choice(login, club, game_master):
    a = _hero(club, game_master, "Alpha")
    client = login(game_master)
    client.get(_pages(club, a, double=True))
    client.post(_pages(club, a, double=False))
    assert "checked" in client.get(_picker(club)).content.decode().split("ts-double-sided")[1][:40]


def test_blank_page_only_after_odd_sheets_and_never_last(login, club, game_master):
    wiz = factories.wizard(club, Membership.objects.get(user=game_master, club=club))
    _choose_spell(club, wiz)
    wiz.name = "Aaa"
    wiz.save()
    plain = _hero(club, game_master, "Bbb")
    client = login(game_master)
    first = client.get(_pages(club, wiz, plain)).content.decode()
    assert first.count(BLANK) == 1
    assert first.index(BLANK) < first.index("Bbb: Inventory")
    wiz.name = "Zzz"
    wiz.save()
    last = client.get(_pages(club, plain, wiz)).content.decode()
    assert BLANK not in last
    assert BLANK not in client.get(_pages(club, wiz, plain, double=False)).content.decode()


def test_page_count(club, player):
    today = timezone.localdate()
    plain = _hero(club, player, "Plain")
    wiz = factories.wizard(club, Membership.objects.get(user=player, club=club))
    _choose_spell(club, wiz)
    count = {
        c.name: printing.sheet_context(tracker_for(c), today, character=c)["pages"]
        for c in (plain, wiz)
    }
    assert count["Plain"] == 2
    assert count[wiz.name] == 3
