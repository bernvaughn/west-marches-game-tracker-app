"""Setup warnings for a casting subclass and its level table."""

import pytest
from django.urls import reverse

from character_options.models import OptionFeature
from spells import casting
from spells.models import Spell
from spells.tests.test_spell_list_class import setup  # noqa: F401

pytestmark = [pytest.mark.django_db, pytest.mark.story("U874")]

MARK = "Setup problem."


def _urls(club, knight):
    feature = OptionFeature.objects.get(subclass=knight, name="Spellcasting")
    args = [club.slug, "subclasses", knight.pk]
    return (
        reverse("character_options:feature_list", args=args),
        reverse("character_options:feature_edit", args=[*args, feature.pk]),
        feature,
    )


@pytest.mark.parametrize("name", ["Prepared", "Spells prepared", "Known"])
def test_unread_columns_warn(name):
    assert casting.unread_count_columns({"columns": [name]}) == [name]


@pytest.mark.parametrize(
    "name", ["Cantrips", "Prepared Spells", " spells known ", "Spell Slots", "Rage"]
)
def test_read_columns_are_quiet(name):
    assert casting.unread_count_columns({"columns": [name]}) == []


def test_no_spell_list_warns_on_both_pages(club, club_admin_client, setup):  # noqa: F811
    _hero, _fighter, _wizard, knight, _bolt = setup
    for url in _urls(club, knight)[:2]:
        page = club_admin_client.get(url)
        assert page.status_code == 200
        body = page.content.decode()
        assert MARK in body
        assert "Eldritch Knight casts spells" in body
        assert "no Fighter spells" in body


def test_unread_column_warns_on_both_pages(club, club_admin_client, setup):  # noqa: F811
    _hero, _fighter, wizard, knight, _bolt = setup
    knight.spell_list_class = wizard
    knight.save()
    list_url, edit_url, feature = _urls(club, knight)
    feature.level_table = {
        "columns": ["Cantrips", "Prepared"],
        "rows": [{"level": 3, "values": ["2", "3"]}],
    }
    feature.save()
    for url in (list_url, edit_url):
        body = club_admin_client.get(url).content.decode()
        assert "a column &quot;Prepared&quot; that the app does not read" in body
        assert "Spells known" in body


def test_correct_setups_are_quiet(club, club_admin_client, setup):  # noqa: F811
    _hero, fighter, wizard, knight, _bolt = setup
    list_url, edit_url, feature = _urls(club, knight)
    # The class has a spell.
    Spell.objects.create(club=club, name="Shield", level=1, edition="2024").classes.add(fighter)
    for url in (list_url, edit_url):
        assert MARK not in club_admin_client.get(url).content.decode()
    # A spell list class and no class spell.
    Spell.objects.filter(classes=fighter).delete()
    knight.spell_list_class = wizard
    knight.save()
    for url in (list_url, edit_url):
        assert MARK not in club_admin_client.get(url).content.decode()
    # No casting feature.
    knight.spell_list_class = None
    knight.save()
    feature.effects = []
    feature.save()
    for url in (list_url, edit_url):
        assert MARK not in club_admin_client.get(url).content.decode()


def test_pages_change_nothing(club, club_admin_client, setup):  # noqa: F811
    _hero, _fighter, _wizard, knight, _bolt = setup
    list_url, edit_url, feature = _urls(club, knight)
    table = feature.level_table
    count = Spell.objects.count()
    for url in (list_url, edit_url):
        club_admin_client.get(url)
    knight.refresh_from_db()
    feature.refresh_from_db()
    assert knight.spell_list_class_id is None
    assert feature.level_table == table
    assert Spell.objects.count() == count


@pytest.mark.story("U875")
def test_choose_spells_gives_reason(club, login, player, setup):  # noqa: F811
    hero, _fighter, wizard, knight, _bolt = setup
    url = reverse("spells:choose", args=[club.slug, hero.pk])
    body = login(player).get(url).content.decode()
    assert "There are no spells to choose." in body
    assert "Ask a club admin" in body
    knight.spell_list_class = wizard
    knight.save()
    body = login(player).get(url).content.decode()
    assert "There are no spells to choose." not in body


@pytest.mark.story("U875")
def test_choose_spells_names_empty_list_class(club, login, player, setup):  # noqa: F811
    hero, _fighter, wizard, knight, bolt = setup
    knight.spell_list_class = wizard
    knight.save()
    bolt.classes.clear()
    bolt.classes.add(knight.character_class)
    body = login(player).get(reverse("spells:choose", args=[club.slug, hero.pk])).content.decode()
    assert "has no Wizard spells" in body
