"""A club edit of a seeded field on an SRD row sets srd_edited (U719)."""

import pytest
from django.urls import reverse

from agent_access.change_kinds.feat import _save_fields as save_feat
from agent_access.change_kinds.subclass import _save_fields as save_subclass
from character_options.models import CharacterClass, Feat, OptionFeature, Species, Subclass
from character_options.srd_edits import note_srd_edit
from character_options.srd_seed import seed_srd_features

pytestmark = [pytest.mark.django_db, pytest.mark.story("U719")]


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


@pytest.fixture
def feat(club):
    return Feat.objects.create(
        club=club, name="Alert", description="Line one\nLine two", is_srd=True
    )


@pytest.fixture
def feature(club, fighter):
    return OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="Rage",
        is_srd=True,
        uses_kind="fixed",
        uses_count=2,
        recharge="long",
    )


def post(club, feature, **extra):
    data = {
        "name": feature.name,
        "level": str(feature.level),
        "description": feature.description,
        "choice_count": "0",
        "uses_kind": feature.uses_kind,
        "uses_count": str(feature.uses_count),
        "uses_ability": feature.uses_ability,
        "recharge": feature.recharge,
        **extra,
    }
    return data


def edit_feature(club, club_admin, login, feature, **extra):
    url = reverse(
        "character_options:feature_edit",
        args=[club.slug, "classes", feature.character_class.pk, feature.pk],
    )
    r = login(club_admin).post(url, post(club, feature, **extra))
    assert r.status_code == 302, r.context["form"].errors
    feature.refresh_from_db()


def test_feature_edit_sets_flag(club, club_admin, login, feature):
    edit_feature(club, club_admin, login, feature, uses_count="3")
    assert feature.srd_edited


def test_feature_unchanged_save_keeps_flag_off(club, club_admin, login, feature):
    edit_feature(club, club_admin, login, feature)
    assert not feature.srd_edited


def test_feature_description_crlf_is_not_an_edit(club, club_admin, login, feature):
    feature.description = "a\nb"
    feature.save()
    edit_feature(club, club_admin, login, feature, description="a\r\nb")
    assert not feature.srd_edited


def test_feat_edit_sets_flag(club, club_admin, login, feat):
    url = reverse("character_options:feat_edit", args=[club.slug, feat.pk])
    data = {
        "name": "Alert",
        "edition": "",
        "category": "general",
        "description": "Line one\r\nLine two",
    }
    login(club_admin).post(url, data)
    feat.refresh_from_db()
    assert not feat.srd_edited
    login(club_admin).post(url, {**data, "description": "New"})
    feat.refresh_from_db()
    assert feat.srd_edited


def test_not_srd_row_stays_false(club, feat):
    feat.is_srd = False
    feat.description = "x"
    assert not note_srd_edit(feat)
    assert not feat.srd_edited


def test_sort_order_is_not_an_edit(feat):
    feat.sort_order = 99
    assert not note_srd_edit(feat)


def test_agent_save_sets_flag(club, fighter, feat):
    sub = Subclass.objects.create(club=club, character_class=fighter, name="Champion", is_srd=True)
    save_subclass(sub, {"description": "Changed"})
    save_feat(feat, {"sort_order": 5})
    sub.refresh_from_db()
    feat.refresh_from_db()
    assert sub.srd_edited
    assert not feat.srd_edited
    save_feat(feat, {"description": "Changed"})
    feat.refresh_from_db()
    assert feat.srd_edited


def test_list_shows_edited_badge_and_sentence(club, club_admin, login, feat):
    url = reverse("character_options:feat_list", args=[club.slug])
    html = login(club_admin).get(url).content.decode()
    assert "SRD, edited" not in html
    assert "This club has changed some of these entries." not in html
    Feat.objects.filter(pk=feat.pk).update(srd_edited=True)
    html = login(club_admin).get(url).content.decode()
    assert "SRD, edited" in html
    assert "This club has changed some of these entries." in html


def test_reseed_keeps_and_lists_edited_rows(club):
    CharacterClass.objects.create(club=club, name="Fighter")
    Species.objects.create(club=club, name="Elf")
    seed_srd_features(club)
    feat = Feat.objects.filter(club=club, is_srd=True).first()
    assert feat is not None
    feat.description = "Mine"
    feat.effects = []
    note_srd_edit(feat)
    feat.save()
    report = seed_srd_features(club)
    feat.refresh_from_db()
    assert feat.description == "Mine"
    assert feat.effects == []
    assert f"Feat: {feat.name}" in report.kept_edited
