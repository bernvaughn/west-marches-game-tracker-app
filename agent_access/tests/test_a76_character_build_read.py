"""A76: agents list subclasses, feats and features."""

import pytest

from character_options.models import (
    Background,
    CharacterClass,
    Feat,
    FeatureOption,
    OptionFeature,
    Species,
    Subclass,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("A76")]


def _data(res):
    return res["structuredContent"]


@pytest.fixture
def secret(gm_connection):
    return gm_connection[1]


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter", sort_order=1)


@pytest.fixture
def wizard(club):
    return CharacterClass.objects.create(club=club, name="Wizard", sort_order=2)


def test_subclasses_order_page_and_fields(call, secret, club, fighter, wizard):
    Subclass.objects.create(club=club, character_class=wizard, name="Evoker")
    Subclass.objects.create(club=club, character_class=fighter, name="Champion", sort_order=2)
    Subclass.objects.create(club=club, character_class=fighter, name="Battle Master", sort_order=1)
    err, res = call(secret, "list_subclasses")
    assert not err
    data = _data(res)
    assert [s["name"] for s in data["subclasses"]] == ["Battle Master", "Champion", "Evoker"]
    assert set(data["subclasses"][0]) == {
        "subclass_id",
        "class_id",
        "class_name",
        "spell_list_class_id",
        "spell_list_class_name",
        "name",
        "description",
        "sort_order",
        "is_active",
        "is_srd",
        "srd_edited",
        "edition",
    }
    err, res = call(secret, "list_subclasses", limit=1, offset=1)
    data = _data(res)
    assert [s["name"] for s in data["subclasses"]] == ["Champion"]
    assert data["total"] == 3
    assert data["has_more"] is True


def test_subclasses_filter_scope_and_active(call, secret, club, other_club, fighter, wizard):
    Subclass.objects.create(club=club, character_class=fighter, name="Champion")
    Subclass.objects.create(club=club, character_class=fighter, name="Old", is_active=False)
    Subclass.objects.create(club=club, character_class=wizard, name="Evoker")
    foreign = CharacterClass.objects.create(club=other_club, name="Rogue")
    Subclass.objects.create(club=other_club, character_class=foreign, name="Thief")
    err, res = call(secret, "list_subclasses", class_id=fighter.pk)
    assert [s["name"] for s in _data(res)["subclasses"]] == ["Champion", "Old"]
    err, res = call(secret, "list_subclasses", class_id=fighter.pk, active_only=True)
    assert [s["name"] for s in _data(res)["subclasses"]] == ["Champion"]
    err, res = call(secret, "list_subclasses")
    assert "Thief" not in [s["name"] for s in _data(res)["subclasses"]]
    err, res = call(secret, "list_subclasses", class_id=foreign.pk)
    assert err
    assert "in this club" in res["content"][0]["text"]


def test_feats_order_filter_and_fields(call, secret, club, other_club):
    Feat.objects.create(club=club, name="Tough", category="origin", sort_order=2)
    Feat.objects.create(club=club, name="Alert", category="origin", sort_order=1)
    Feat.objects.create(club=club, name="Grappler", category="general", is_active=False)
    Feat.objects.create(club=other_club, name="Foreign", category="origin")
    err, res = call(secret, "list_feats")
    data = _data(res)
    assert [f["name"] for f in data["feats"]] == ["Grappler", "Alert", "Tough"]
    assert set(data["feats"][0]) == {
        "feat_id",
        "name",
        "category",
        "prerequisite",
        "repeatable",
        "description",
        "sort_order",
        "is_active",
        "is_srd",
        "srd_edited",
        "edition",
        "effects",
    }
    err, res = call(secret, "list_feats", category="origin")
    assert [f["name"] for f in _data(res)["feats"]] == ["Alert", "Tough"]
    err, res = call(secret, "list_feats", active_only=True)
    assert "Grappler" not in [f["name"] for f in _data(res)["feats"]]
    err, res = call(secret, "list_feats", category="nope")
    assert err
    assert "origin" in res["content"][0]["text"]


@pytest.fixture
def sources(club, fighter):
    sub = Subclass.objects.create(club=club, character_class=fighter, name="Champion")
    species = Species.objects.create(club=club, name="Elf")
    bg = Background.objects.create(club=club, name="Sage")
    OptionFeature.objects.create(club=club, background=bg, name="Researcher")
    OptionFeature.objects.create(club=club, subclass=sub, name="Crit", level=3)
    OptionFeature.objects.create(club=club, character_class=fighter, name="Second Wind", level=1)
    style = OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="Style",
        level=1,
        sort_order=1,
        choice_kind="option",
        choice_count=1,
    )
    FeatureOption.objects.create(
        feature=style, name="Archery", sort_order=1, is_srd=True, srd_edited=True
    )
    FeatureOption.objects.create(feature=style, name="Dueling", sort_order=2, is_active=False)
    OptionFeature.objects.create(
        club=club, species=species, name="Darkvision", grants_tools=["lute"]
    )
    return {"sub": sub, "species": species, "bg": bg}


def test_features_order_and_fields(call, secret, sources):
    err, res = call(secret, "list_option_features")
    assert not err
    rows = _data(res)["features"]
    assert [(r["source_type"], r["name"]) for r in rows] == [
        ("species", "Darkvision"),
        ("classes", "Second Wind"),
        ("classes", "Style"),
        ("subclasses", "Crit"),
        ("backgrounds", "Researcher"),
    ]
    assert set(rows[0]) == {
        "feature_id",
        "source_type",
        "source_id",
        "source_name",
        "name",
        "level",
        "description",
        "sort_order",
        "is_active",
        "is_srd",
        "srd_edited",
        "edition",
        "grants_skills",
        "grants_saves",
        "grants_tools",
        "spells",
        "choice_kind",
        "choice_count",
        "choice_count_kind",
        "choice_from",
        "class_role",
        "uses_kind",
        "uses_count",
        "uses_ability",
        "recharge",
        "recharge_dice",
        "restore_with",
        "resource",
        "level_table",
        "formulas",
        "effects",
        "subclasses",
        "options",
    }
    assert rows[0]["grants_tools"] == ["lute"]
    assert rows[1]["grants_tools"] == []
    style = rows[2]
    assert [o["name"] for o in style["options"]] == ["Archery", "Dueling"]
    assert set(style["options"][0]) == {
        "option_id",
        "name",
        "description",
        "sort_order",
        "is_active",
        "is_srd",
        "srd_edited",
        "effects",
    }
    assert style["options"][0]["is_srd"] and style["options"][0]["srd_edited"]
    err, res = call(secret, "list_option_features", limit=2, offset=3)
    data = _data(res)
    assert [r["name"] for r in data["features"]] == ["Crit", "Researcher"]
    assert data["total"] == 5
    assert data["has_more"] is False


def test_features_filters(call, secret, sources):
    err, res = call(secret, "list_option_features", source_type="classes")
    assert [r["name"] for r in _data(res)["features"]] == ["Second Wind", "Style"]
    err, res = call(
        secret, "list_option_features", source_type="subclasses", source_id=sources["sub"].pk
    )
    assert [r["name"] for r in _data(res)["features"]] == ["Crit"]
    for kwargs in ({"source_type": "bogus"}, {"source_id": 1}):
        err, res = call(secret, "list_option_features", **kwargs)
        assert err


def test_features_scope_and_active_only(call, secret, other_club, sources):
    foreign = Species.objects.create(club=other_club, name="Orc")
    OptionFeature.objects.create(club=other_club, species=foreign, name="Foreign")
    err, res = call(secret, "list_option_features", source_type="species", source_id=foreign.pk)
    assert err
    assert "in this club" in res["content"][0]["text"]
    err, res = call(secret, "list_option_features")
    assert "Foreign" not in [r["name"] for r in _data(res)["features"]]
    OptionFeature.objects.filter(name="Darkvision").update(is_active=False)
    err, res = call(secret, "list_option_features", active_only=True)
    rows = _data(res)["features"]
    assert "Darkvision" not in [r["name"] for r in rows]
    style = next(r for r in rows if r["name"] == "Style")
    assert [o["name"] for o in style["options"]] == ["Archery"]
    err, res = call(secret, "list_option_features")
    assert "Darkvision" in [r["name"] for r in _data(res)["features"]]


@pytest.mark.story("A84")
def test_subclass_choice_lists_subclasses(
    call, secret, club, fighter, django_assert_max_num_queries
):
    OptionFeature.objects.create(
        club=club, character_class=fighter, name="Archetype", choice_kind="subclass"
    )
    OptionFeature.objects.create(club=club, character_class=fighter, name="Second Wind")
    Subclass.objects.create(club=club, character_class=fighter, name="Champion", sort_order=2)
    Subclass.objects.create(club=club, character_class=fighter, name="Brute", sort_order=1)
    Subclass.objects.create(club=club, character_class=fighter, name="Off", is_active=False)
    err, res = call(secret, "list_option_features")
    assert not err
    rows = {r["name"]: r for r in _data(res)["features"]}
    assert [s["name"] for s in rows["Archetype"]["subclasses"]] == ["Brute", "Champion"]
    assert set(rows["Archetype"]["subclasses"][0]) == {"subclass_id", "name", "edition"}
    assert rows["Second Wind"]["subclasses"] == []


@pytest.mark.story("A84")
def test_subclass_choice_edition_rule(call, secret, club, fighter):
    OptionFeature.objects.create(
        club=club, character_class=fighter, name="Old", choice_kind="subclass", edition="2014"
    )
    Subclass.objects.create(club=club, character_class=fighter, name="A", edition="2014")
    Subclass.objects.create(club=club, character_class=fighter, name="B", edition="2024")
    Subclass.objects.create(club=club, character_class=fighter, name="C")
    err, res = call(secret, "list_option_features")
    names = [s["name"] for s in _data(res)["features"][0]["subclasses"]]
    assert names == ["A", "C"]


@pytest.mark.story("A84")
def test_subclass_queries_do_not_grow_per_row(call, secret, club, fighter):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    Subclass.objects.create(club=club, character_class=fighter, name="A")
    OptionFeature.objects.create(
        club=club, character_class=fighter, name="F0", choice_kind="subclass"
    )
    with CaptureQueriesContext(connection) as one:
        call(secret, "list_option_features")
    for i in range(1, 6):
        OptionFeature.objects.create(
            club=club, character_class=fighter, name=f"F{i}", level=i, choice_kind="subclass"
        )
    with CaptureQueriesContext(connection) as many:
        call(secret, "list_option_features")
    assert len(many) == len(one)
