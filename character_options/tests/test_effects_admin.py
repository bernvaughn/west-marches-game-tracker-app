"""Tests for the effect rows on the feat, feature and option forms."""

import pytest
from django.urls import reverse

from character_build.tests import effect_factories as ef
from character_options.models import CharacterClass, Feat, FeatureOption, OptionFeature, Subclass

HX = {"HTTP_HX_REQUEST": "true"}
STORY = pytest.mark.story("U629")


def feat_url(name, club, *args):
    return reverse(f"character_options:feat_{name}", args=[club.slug, *args])


def feature_url(name, club, source, *args):
    return reverse(
        f"character_options:feature_{name}", args=[club.slug, "classes", source.pk, *args]
    )


def rows(*rows_, prefix="effects", initial=0):
    """Return posted effect rows. Each row is a dict of field values."""
    data = {
        f"{prefix}-TOTAL_FORMS": str(len(rows_)),
        f"{prefix}-INITIAL_FORMS": str(initial),
        f"{prefix}-MIN_NUM_FORMS": "0",
        f"{prefix}-MAX_NUM_FORMS": "10",
    }
    for n, row in enumerate(rows_):
        row = {"amount": "fixed", "condition": "always", **row}
        for key, value in row.items():
            data[f"{prefix}-{n}-{key}"] = value
    return data


def feat_data(*effect_rows, initial=0, **extra):
    data = {"name": "Tough", "category": "general", "description": "x"}
    data.update(rows(*effect_rows, initial=initial))
    data.update(extra)
    return data


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


@pytest.mark.django_db
@STORY
def test_add_tough_and_observant(club, other_club, club_admin, login):
    c = login(club_admin)
    tough = {"target": "max_hp", "amount": "per_level", "value": "2"}
    assert c.post(feat_url("create", club), feat_data(tough, {})).status_code == 302
    feat = Feat.objects.get()
    assert feat.effects == ef.tough(other_club).effects
    observant = {"target": "passive_perception", "value": "5"}
    data = feat_data(observant, name="Observant")
    c.post(feat_url("create", club), data)
    assert Feat.objects.get(name="Observant").effects == ef.observant(other_club).effects


@pytest.mark.django_db
@STORY
def test_asi_choice_row(club, other_club, club_admin, login):
    c = login(club_admin)
    row = {
        "target": "ability",
        "key": "choice",
        "choose_count": "2",
        "same_max": "2",
        "value": "1",
        "cap": "20",
    }
    c.post(feat_url("create", club), feat_data(row, name="Ability Score Improvement"))
    saved = Feat.objects.get().effects
    assert saved == ef.asi_feat(other_club).effects


@pytest.mark.django_db
@STORY
def test_edit_keeps_id_and_remove_deletes(club, club_admin, login):
    feat = ef.observant(club)
    c = login(club_admin)
    row = {"id": "e1", "target": "passive_perception", "value": "3"}
    c.post(feat_url("edit", club, feat.pk), feat_data(row, name="Observant", initial=1))
    feat.refresh_from_db()
    assert (feat.effects[0]["id"], feat.effects[0]["value"]) == ("e1", 3)
    row["DELETE"] = "on"
    c.post(feat_url("edit", club, feat.pk), feat_data(row, name="Observant", initial=1))
    feat.refresh_from_db()
    assert feat.effects == []


@pytest.mark.django_db
@STORY
def test_new_row_never_reuses_a_saved_id(club, club_admin, login):
    feat = ef.observant(club)
    c = login(club_admin)
    old = {"id": "e1", "target": "passive_perception", "value": "5", "DELETE": "on"}
    new = {"id": "zz9", "target": "initiative", "value": "2"}
    c.post(feat_url("edit", club, feat.pk), feat_data(old, new, name="Observant", initial=1))
    feat.refresh_from_db()
    assert [e["target"] for e in feat.effects] == ["initiative"]
    assert feat.effects[0]["id"] not in ("e1", "zz9")


@pytest.mark.django_db
@STORY
def test_bad_row_shows_error_and_saves_nothing(club, club_admin, login):
    feat = ef.observant(club)
    c = login(club_admin)
    bad = {"id": "e1", "target": "passive_perception", "value": "0"}
    data = feat_data(bad, name="Observant", initial=1)
    response = c.post(feat_url("edit", club, feat.pk), data)
    assert response.status_code == 200
    assert "The value is a whole number" in response.content.decode()
    feat.refresh_from_db()
    assert feat.effects[0]["value"] == 5
    assert c.post(feat_url("edit", club, feat.pk), data, **HX).status_code == 400


@pytest.mark.django_db
@STORY
def test_blank_rows_are_ignored(club, club_admin, login):
    c = login(club_admin)
    c.post(feat_url("create", club), feat_data({}, {}))
    assert Feat.objects.get().effects == []


@pytest.mark.django_db
@STORY
def test_post_without_rows_keeps_effects(club, club_admin, login):
    feat = ef.tough(club)
    c = login(club_admin)
    c.post(feat_url("edit", club, feat.pk), {"name": "Tough", "category": "general"})
    feat.refresh_from_db()
    assert len(feat.effects) == 1


@pytest.mark.django_db
@STORY
def test_subclass_form_has_no_effect_rows(club, club_admin, login, fighter):
    c = login(club_admin)
    page = c.get(reverse("character_options:subclass_create", args=[club.slug, fighter.pk]))
    assert "effects-TOTAL_FORMS" not in page.content.decode()
    assert "effects-TOTAL_FORMS" in c.get(feat_url("create", club)).content.decode()


@pytest.mark.django_db
@STORY
def test_feature_effects_and_choice_kind(club, club_admin, login, fighter):
    c = login(club_admin)
    choice = {"target": "skill", "key": "choice", "choose_count": "1", "value": "2"}
    data = {"name": "Skilled", "level": "1", "choice_count": "0", **rows(choice)}
    assert c.post(feature_url("create", club, fighter), data).status_code == 302
    assert OptionFeature.objects.get().effects[0]["key"] == "choice"
    OptionFeature.objects.all().delete()
    data.update(choice_kind="skill", choice_count="1")
    response = c.post(feature_url("create", club, fighter), data)
    assert response.status_code == 200
    assert "A feature with a choice cannot also hold a player choice." in response.content.decode()
    assert not OptionFeature.objects.exists()


@pytest.mark.django_db
@STORY
def test_fill_table_keeps_effect_rows(club, club_admin, login, fighter):
    sub = Subclass.objects.create(club=club, character_class=fighter, name="Knight")
    c = login(club_admin)
    row = {"target": "max_hp", "amount": "per_level", "value": "2"}
    data = {"name": "Casting", "level": "3", "fill_table": "third_caster", **rows(row, {})}
    url = reverse("character_options:feature_create", args=[club.slug, "subclasses", sub.pk])
    page = c.post(url, data).content.decode()
    assert 'name="effects-0-value" value="2"' in page
    assert 'value="per_level" selected' in page


@pytest.mark.django_db
@STORY
def test_option_effects(club, club_admin, login, fighter):
    feature = OptionFeature.objects.create(
        club=club, name="Style", character_class=fighter, choice_kind="option"
    )
    option = FeatureOption.objects.create(feature=feature, name="Tank")
    c = login(club_admin)
    edit = feature_url("option_edit", club, fighter, feature.pk, option.pk)
    prefix = f"opt{option.pk}"
    row = {"target": "ac", "value": "1"}
    data = {"name": "Tank", "description": "", **rows(row, prefix=prefix)}
    assert c.post(edit, data, **HX).status_code == 200
    option.refresh_from_db()
    assert option.effects[0]["target"] == "ac"
    bad = {"name": "Tank", **rows({"target": "ac", "value": "0"}, prefix=prefix)}
    response = c.post(edit, bad, **HX)
    assert response.status_code == 400
    assert "The value is a whole number" in response.content.decode()
    plain = c.post(edit, bad)
    assert "The value is a whole number" in plain.content.decode()
    option.refresh_from_db()
    assert option.effects[0]["value"] == 1


@pytest.mark.django_db
@STORY
def test_lists_show_effects_in_words(club, club_admin, login, fighter):
    ef.tough(club)
    OptionFeature.objects.create(
        club=club,
        name="Hardy",
        character_class=fighter,
        effects=[{"target": "max_hp", "amount": "per_level", "value": 2}],
    )
    c = login(club_admin)
    assert "Max HP +2 per level" in c.get(feat_url("list", club)).content.decode()
    page = c.get(feature_url("list", club, fighter)).content.decode()
    assert "Max HP +2 per level" in page
