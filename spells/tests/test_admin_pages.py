"""Tests for the club admin spell pages."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from character_options.models import CharacterClass
from player_characters.models import Character
from spells.models import CharacterSpell, Spell
from spells.tests import factories

pytestmark = [pytest.mark.django_db, pytest.mark.story("U749")]


def url(name, club, *args):
    return reverse(f"spell_admin:{name}", args=[club.slug, *args])


def test_add_with_name_and_level_only(club, club_admin, login):
    c = login(club_admin)
    resp = c.post(url("create", club), {"name": " Zap ", "level": "2", "edition": ""})
    assert resp.status_code == 302
    spell = Spell.objects.get()
    assert (spell.name, spell.level, spell.club) == ("Zap", 2, club)


def test_edit_every_optional_field(club, club_admin, login):
    wizard = factories.wizard_class(club)
    spell = Spell.objects.create(club=club, name="Zap", level=1)
    data = {
        "name": "Zap",
        "edition": "2024",
        "level": "3",
        "school": "evocation",
        "casting_time": "Action",
        "range": "60 feet",
        "verbal": "on",
        "somatic": "on",
        "material": "a spark",
        "duration": "1 minute",
        "concentration": "on",
        "ritual": "on",
        "classes": [wizard.pk],
        "attack": "ranged",
        "save_ability": "dexterity",
        "damage_dice": "8d6",
        "damage_type": "fire",
        "description": "A bolt.",
        "scaling_by": "slot_level",
        "scaling_table": "Level | Damage\n5 | 10d6\n9 | 12d6",
        "scaling_text": "More dice.",
    }
    assert login(club_admin).post(url("edit", club, spell.pk), data).status_code == 302
    spell.refresh_from_db()
    assert spell.scaling_table == {
        "columns": ["Damage"],
        "rows": [{"level": 5, "values": ["10d6"]}, {"level": 9, "values": ["12d6"]}],
    }
    assert (spell.school, spell.damage_dice, spell.concentration, spell.ritual) == (
        "evocation",
        "8d6",
        True,
        True,
    )
    assert list(spell.classes.all()) == [wizard]
    page = login(club_admin).get(url("edit", club, spell.pk))
    assert "5 | 10d6" in page.content.decode()


def test_bad_input_shows_errors(club, other_club, club_admin, login):
    foreign = CharacterClass.objects.create(club=other_club, name="Foe", hit_die=8)
    c = login(club_admin)
    base = {"name": "Zap", "level": "1", "edition": ""}
    for extra in (
        {"scaling_table": "nonsense", "scaling_by": "slot_level"},
        {"damage_dice": "lots"},
        {"classes": [foreign.pk]},
    ):
        resp = c.post(url("create", club), {**base, **extra})
        assert resp.status_code == 400
    assert not Spell.objects.exists()


def test_duplicate_name_refused(club, club_admin, login):
    factories.fire_bolt(club)
    resp = login(club_admin).post(
        url("create", club), {"name": "fire bolt", "level": "0", "edition": "2024"}
    )
    assert resp.status_code == 400
    assert Spell.objects.count() == 1


def test_non_admins_get_403_and_anonymous_is_sent_to_login(
    club, club_admin, game_master, player, login, client
):
    spell = factories.fire_bolt(club)
    targets = [
        ("get", url("list", club)),
        ("get", url("create", club)),
        ("post", url("create", club)),
        ("get", url("detail", club, spell.pk)),
        ("get", url("edit", club, spell.pk)),
        ("post", url("turn_off", club, spell.pk)),
        ("get", url("delete", club, spell.pk)),
        ("post", url("delete", club, spell.pk)),
    ]
    for user in (game_master, player):
        c = login(user)
        for method, target in targets:
            assert getattr(c, method)(target).status_code == 403, (user, target)
    assert client.get(url("list", club)).status_code == 302
    assert Spell.objects.filter(pk=spell.pk, is_active=True).exists()


def test_filters(club, club_admin, login):
    wizard = factories.wizard_class(club, edition="2024")
    bolt = factories.fire_bolt(club)
    ball = factories.fireball(club, edition="2014")
    bolt.classes.add(wizard)
    Spell.objects.create(club=club, name="Calm", level=1, school="enchantment", is_active=False)
    c = login(club_admin)

    def names(**params):
        resp = c.get(url("list", club), params)
        return {r.name for r in resp.context["rows"]}

    assert names() == {"Fire Bolt", "Fireball", "Calm"}
    assert names(level="3") == {"Fireball"}
    assert names(school="enchantment") == {"Calm"}
    assert names(**{"class": wizard.pk}) == {"Fire Bolt"}
    assert names(edition="2014") == {"Fireball", "Calm"}
    assert names(active="off") == {"Calm"}
    assert names(active="on") == {"Fire Bolt", "Fireball"}
    assert names(level="junk") == {"Fire Bolt", "Fireball", "Calm"}
    assert ball.pk


def test_srd_credit_only_with_srd_rows(club, club_admin, login):
    c = login(club_admin)
    factories.fire_bolt(club)
    assert not c.get(url("list", club)).context["show_srd_credit"]
    Spell.objects.create(club=club, name="Srd One", level=1, edition="2024", is_srd=True)
    assert c.get(url("list", club)).context["show_srd_credit"]


def test_editing_srd_spell_sets_edited(club, club_admin, login):
    wizard = factories.wizard_class(club)
    spell = Spell.objects.create(
        club=club, name="Srd One", level=1, edition="2024", is_srd=True, description="Old."
    )
    c = login(club_admin)
    base = {"name": "Srd One", "level": "1", "edition": "2024", "description": "Old."}
    c.post(url("edit", club, spell.pk), {**base, "classes": [wizard.pk]})
    spell.refresh_from_db()
    assert not spell.srd_edited
    assert list(spell.classes.all()) == [wizard]
    c.post(url("edit", club, spell.pk), {**base, "description": "New."})
    spell.refresh_from_db()
    assert spell.srd_edited


def test_picked_spell_cannot_be_deleted_but_can_be_turned_off(club, club_admin, player, login):
    spell = factories.fire_bolt(club)
    owner = Membership.objects.get(user=player, club=club)
    character = Character.objects.create(club=club, owner=owner, name="Aria")
    CharacterSpell.objects.create(character=character, spell=spell, source_key="x", list="cantrip")
    c = login(club_admin)
    assert "Picked by 1 character" in c.get(url("delete", club, spell.pk)).content.decode()
    c.post(url("delete", club, spell.pk))
    assert Spell.objects.filter(pk=spell.pk).exists()
    c.post(url("turn_off", club, spell.pk))
    spell.refresh_from_db()
    assert not spell.is_active
    c.post(url("turn_on", club, spell.pk))
    spell.refresh_from_db()
    assert spell.is_active


def test_srd_spell_cannot_be_deleted_and_club_spell_can(club, club_admin, login):
    srd = Spell.objects.create(club=club, name="Srd One", level=1, is_srd=True)
    mine = Spell.objects.create(club=club, name="Mine", level=1)
    c = login(club_admin)
    c.post(url("delete", club, srd.pk))
    assert Spell.objects.filter(pk=srd.pk).exists()
    assert c.get(url("delete", club, mine.pk)).status_code == 200
    assert c.post(url("delete", club, mine.pk)).status_code == 302
    assert not Spell.objects.filter(pk=mine.pk).exists()


def test_turn_off_ignores_unsafe_next(club, club_admin, login):
    spell = factories.fire_bolt(club)
    resp = login(club_admin).post(
        url("turn_off", club, spell.pk), {"next": "https://evil.example/"}
    )
    assert resp["Location"] == url("list", club)


def test_turn_off_ignores_http_next_on_secure_request(club, club_admin, login):
    spell = factories.fire_bolt(club)
    resp = login(club_admin).post(
        url("turn_off", club, spell.pk),
        {"next": "http://testserver/elsewhere/"},
        secure=True,
    )
    assert resp["Location"] == url("list", club)


def test_nav_links_to_spells_and_detail_shows_text(club, club_admin, login):
    spell = factories.fireball(club, description="A bright streak.")
    c = login(club_admin)
    feats = c.get(reverse("character_options:feat_list", args=[club.slug]))
    assert url("list", club) in feats.content.decode()
    body = c.get(url("detail", club, spell.pk)).content.decode()
    assert "A bright streak." in body
    assert "1d6 for each slot level" in body
    assert "Casting time" in body


def test_classes_label_comes_before_the_checkboxes(club, club_admin, login):
    factories.wizard_class(club)
    body = login(club_admin).get(url("create", club)).content.decode()
    assert body.index('class="form-label">Classes</label>') < body.index('name="classes"')
