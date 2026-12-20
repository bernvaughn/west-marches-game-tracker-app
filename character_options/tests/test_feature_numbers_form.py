"""Tests for the uses, recharge and level table fields of the feature form."""

import pytest
from django import forms
from django.urls import reverse

from character_options.forms_features import format_level_table, parse_level_table
from character_options.models import (
    Background,
    CharacterClass,
    OptionFeature,
    Species,
    Subclass,
)
from tests.html_utils import strip_tokens

TABLE = "Level | Energy dice | Die\n3 | 4d6 | d6\n5 | 6d8 | d8"
STORED = {
    "columns": ["Energy dice", "Die"],
    "rows": [
        {"level": 3, "values": ["4d6", "d6"]},
        {"level": 5, "values": ["6d8", "d8"]},
    ],
}


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


@pytest.fixture
def sources(club, fighter):
    return {
        "species": Species.objects.create(club=club, name="Elf"),
        "classes": fighter,
        "subclasses": Subclass.objects.create(club=club, character_class=fighter, name="Champ"),
        "backgrounds": Background.objects.create(club=club, name="Sage"),
    }


def url(name, club, kind, source, *args):
    return reverse(f"character_options:feature_{name}", args=[club.slug, kind, source.pk, *args])


def post_data(**extra):
    data = {"name": "Second Wind", "level": "1", "description": "Heal", "choice_count": "0"}
    data.update(extra)
    return data


def create(client, club, fighter, **extra):
    return client.post(url("create", club, "classes", fighter), post_data(**extra))


def error_text(response, field):
    return " ".join(response.context["form"].errors.get(field, []))


@pytest.mark.django_db
@pytest.mark.story("U451")
def test_create_fixed_uses(club, club_admin, login, fighter):
    c = login(club_admin)
    response = create(c, club, fighter, uses_kind="fixed", uses_count="3", recharge="long")
    assert response.status_code == 302
    feature = OptionFeature.objects.get(name="Second Wind")
    assert (feature.uses_kind, feature.uses_count, feature.recharge) == ("fixed", 3, "long")
    listing = c.get(url("list", club, "classes", fighter))
    assert "3 uses, long rest" in listing.content.decode()


@pytest.mark.django_db
@pytest.mark.story("U451")
def test_edit_ability_uses_and_clear(club, club_admin, login, fighter):
    c = login(club_admin)
    create(c, club, fighter, uses_kind="fixed", uses_count="2", recharge="dawn")
    feature = OptionFeature.objects.get()
    edit = url("edit", club, "classes", fighter, feature.pk)
    assert c.get(edit).context["form"].initial["uses_count"] == 2
    response = c.post(
        edit, post_data(uses_kind="ability", uses_ability="charisma", recharge="long")
    )
    assert response.status_code == 302
    feature.refresh_from_db()
    assert (feature.uses_kind, feature.uses_ability, feature.uses_count) == (
        "ability",
        "charisma",
        0,
    )
    assert c.post(edit, post_data()).status_code == 302
    feature.refresh_from_db()
    assert (feature.uses_kind, feature.uses_count, feature.uses_ability) == ("", 0, "")
    assert (feature.recharge, feature.level_table) == ("", {})


@pytest.mark.django_db
@pytest.mark.story("U451")
def test_blank_fields_store_defaults_and_show_no_new_summary(club, club_admin, login, fighter):
    c = login(club_admin)
    assert create(c, club, fighter).status_code == 302
    feature = OptionFeature.objects.get()
    assert (feature.uses_kind, feature.uses_count, feature.uses_ability) == ("", 0, "")
    assert (feature.recharge, feature.level_table) == ("", {})
    body = strip_tokens(c.get(url("list", club, "classes", fighter)))
    assert "uses" not in body.split("Second Wind", 1)[1].split("</tr>")[0]


@pytest.mark.django_db
@pytest.mark.story("U451")
@pytest.mark.parametrize(
    ("extra", "field"),
    [
        ({"uses_kind": "fixed", "uses_count": "0"}, "uses_count"),
        ({"uses_kind": "fixed", "uses_count": "21"}, "uses_count"),
        ({"uses_kind": "proficiency", "uses_count": "2"}, "uses_count"),
        ({"uses_kind": "ability"}, "uses_ability"),
        ({"uses_kind": "proficiency", "uses_ability": "charisma"}, "uses_ability"),
        ({"uses_kind": "bogus"}, "uses_kind"),
        ({"recharge": "bogus"}, "recharge"),
    ],
)
def test_uses_errors(club, club_admin, login, fighter, extra, field):
    response = create(login(club_admin), club, fighter, **extra)
    assert response.status_code == 200
    assert field in response.context["form"].errors
    assert not OptionFeature.objects.exists()


@pytest.mark.django_db
@pytest.mark.story("U452")
def test_create_table_edit_and_list(club, club_admin, login, fighter):
    c = login(club_admin)
    assert create(c, club, fighter, level_table=TABLE).status_code == 302
    feature = OptionFeature.objects.get()
    assert feature.level_table == STORED
    edit = url("edit", club, "classes", fighter, feature.pk)
    assert c.get(edit).context["form"].initial["level_table"] == TABLE
    assert TABLE.replace("\n", "&#10;") in c.get(edit).content.decode() or "4d6" in (
        c.get(edit).content.decode()
    )
    body = c.get(url("list", club, "classes", fighter)).content.decode()
    assert "Level 3: Energy dice 4d6, Die d6" in body
    assert c.post(edit, post_data(level_table="  \n")).status_code == 302
    feature.refresh_from_db()
    assert feature.level_table == {}


@pytest.mark.django_db
@pytest.mark.story("U452")
def test_single_column_summary(club, club_admin, login, fighter):
    c = login(club_admin)
    create(c, club, fighter, level_table="Level | Energy dice\n3 | 4d6\n5 | 6d8")
    body = c.get(url("list", club, "classes", fighter)).content.decode()
    assert "Energy dice: 4d6 at level 3, 6d8 at level 5" in body


BAD = [
    ("Rank | A\n1 | x", "Line 1:"),
    ("Level | A\n1 | x | y", "Line 2:"),
    ("Level | A\none | x", "Line 2:"),
    ("Level | A\n0 | x", "Line 2:"),
    ("Level | A\n21 | x", "Line 2:"),
    ("Level | A\n1 | x\n\n3 | y\n2 | z", "Line 5:"),
    ("Level | A | a\n1 | x | y", "Line 1:"),
    ("Level | " + "n" * 31 + "\n1 | x", "Line 1:"),
    ("Level | A\n1 | " + "v" * 21, "Line 2:"),
    (
        "Level | " + " | ".join(f"c{i}" for i in range(13)) + "\n1 | " + " | ".join("x" * 13),
        "Line 1:",
    ),
    ("Level | A\n" + "\n".join(f"{i} | x" for i in range(1, 22)), "Line 22:"),
    ("Level | A", "Line 1:"),
]


@pytest.mark.django_db
@pytest.mark.story("U452")
@pytest.mark.parametrize(("text", "prefix"), BAD)
def test_table_errors_name_the_line(club, club_admin, login, fighter, text, prefix):
    response = create(login(club_admin), club, fighter, level_table=text, name="")
    assert response.status_code == 200
    assert error_text(response, "level_table").startswith(prefix)
    assert "name" in response.context["form"].errors
    assert not OptionFeature.objects.exists()


@pytest.mark.story("U452")
def test_round_trip_and_line_endings():
    blank = {"columns": ["A", "B"], "rows": [{"level": 1, "values": ["", "x"]}]}
    wide = {
        "columns": [f"c{i}" for i in range(12)],
        "rows": [{"level": 2, "values": [str(i) for i in range(12)]}],
    }
    for table in (blank, wide, STORED):
        assert parse_level_table(format_level_table(table)) == table
    assert format_level_table({}) == ""
    assert parse_level_table("\r\nLevel | A\r\n\r\n1 | x\r\n") == {
        "columns": ["A"],
        "rows": [{"level": 1, "values": ["x"]}],
    }
    assert parse_level_table("") == {}
    with pytest.raises(forms.ValidationError):
        parse_level_table("Level | A\n1 | x | y")


@pytest.mark.django_db
@pytest.mark.story("U451")
def test_non_admins_and_other_clubs_get_404(
    club, other_club, club_admin, game_master, player, login, fighter
):
    feature = OptionFeature.objects.create(club=club, name="Rage", character_class=fighter)
    create_url = url("create", club, "classes", fighter)
    edit_url = url("edit", club, "classes", fighter, feature.pk)
    for user in (game_master, player):
        c = login(user)
        assert c.get(create_url).status_code == 404
        assert c.get(edit_url).status_code == 404
        assert c.post(edit_url, post_data(uses_kind="fixed", uses_count="2")).status_code == 404
    feature.refresh_from_db()
    assert feature.uses_kind == ""


@pytest.mark.django_db
@pytest.mark.story("U451")
def test_admin_of_another_club_gets_404(club, other_club, login, fighter):
    from accounts.models import Membership
    from conftest import _user

    feature = OptionFeature.objects.create(club=club, name="Rage", character_class=fighter)
    outsider = _user("out@example.com", "Out")
    Membership.objects.create(user=outsider, club=other_club, is_club_admin=True)
    edit_url = url("edit", club, "classes", fighter, feature.pk)
    c = login(outsider)
    assert c.get(edit_url).status_code == 404
    assert c.post(edit_url, post_data(uses_kind="fixed", uses_count="2")).status_code == 404


@pytest.mark.django_db
@pytest.mark.story("U793")
def test_restore_cost_in_editor_and_on_sheet(club, club_admin, login, fighter, character, player):
    c = login(club_admin)
    uses = {"uses_kind": "fixed", "uses_count": "1", "recharge": "short_or_long"}
    response = create(c, club, fighter, restore_kind="spell_slot", restore_min_level="2", **uses)
    assert response.status_code == 302
    feature = OptionFeature.objects.get(name="Second Wind")
    assert feature.restore_with == {"kind": "spell_slot", "min_level": 2}
    edit = url("edit", club, "classes", fighter, feature.pk)
    html = c.get(edit).content.decode()
    assert 'value="spell_slot" selected' in html
    assert 'name="restore_min_level" value="2"' in html

    character.class_option = fighter
    character.save()
    sheet = reverse("characters:detail", args=[club.slug, character.pk])
    response = login(player).get(sheet)
    assert response.status_code == 200
    assert "1 use, short or long rest; or spend a level 2+ spell slot" in response.content.decode()

    c = login(club_admin)
    response = c.post(edit, post_data(restore_kind="pact_slot"))
    assert "A restore cost needs uses." in error_text(response, "restore_kind")
    assert c.post(edit, post_data(restore_kind="pact_slot", **uses)).status_code == 302
    feature.refresh_from_db()
    assert feature.restore_with == {"kind": "pact_slot"}
    assert c.post(edit, post_data(**uses)).status_code == 302
    feature.refresh_from_db()
    assert feature.restore_with == {}


@pytest.mark.django_db
@pytest.mark.story("U795")
def test_editor_saves_table_uses_and_pool(club, club_admin, login, fighter):
    c = login(club_admin)
    response = create(
        c,
        club,
        fighter,
        uses_kind="table",
        recharge="long",
        resource="rage",
        level_table="Level | Rages\n1 | 2\n20 | Unlimited",
    )
    assert response.status_code == 302
    feature = OptionFeature.objects.get(name="Second Wind")
    assert (feature.uses_kind, feature.resource) == ("table", "rage")


@pytest.mark.django_db
@pytest.mark.story("U795")
def test_editor_shows_table_and_pool_errors(club, club_admin, login, fighter):
    c = login(club_admin)
    bad = create(c, club, fighter, uses_kind="table", level_table="Level | Rages\n1 | lots")
    assert "first column" in error_text(bad, "uses_kind")
    none = create(c, club, fighter, uses_kind="table")
    assert "need a level table" in error_text(none, "uses_kind")
    pool = create(c, club, fighter, resource="rage")
    assert error_text(pool, "resource") == "A pool needs uses."
    assert not OptionFeature.objects.exists()


@pytest.mark.django_db
@pytest.mark.story("U796")
def test_editor_saves_and_reloads_resource_restore_cost(club, club_admin, login, fighter):
    c = login(club_admin)
    fields = {
        "uses_kind": "fixed",
        "uses_count": "1",
        "recharge": "long",
        "restore_kind": "resource",
        "restore_resource": "sorcery_points",
    }
    bad = create(c, club, fighter, **fields)
    assert error_text(bad, "restore_amount") == "Enter the amount to spend."
    assert create(c, club, fighter, **fields, restore_amount="5").status_code == 302
    feature = OptionFeature.objects.get(name="Second Wind")
    assert feature.restore_with == {"kind": "resource", "resource": "sorcery_points", "amount": 5}
    html = c.get(url("edit", club, "classes", fighter, feature.pk)).content.decode()
    assert 'value="resource" selected' in html
    assert 'value="sorcery_points" selected' in html
    assert 'name="restore_amount" value="5"' in html
