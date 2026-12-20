"""SRD class pool data reaches existing clubs, character sheets and new play copies."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from character_options.models import CharacterClass, OptionFeature
from character_options.services import seed_default_options
from character_options.srd_edits import note_srd_edit
from character_options.srd_seed import seed_srd_features
from play_tracker.tests.factories import make_play_copy
from spells.tests.factories import caster

pytestmark = [pytest.mark.django_db, pytest.mark.story("U795")]


def test_fresh_seed_sets_srd_class_pools(club):
    seed_default_options(club)
    report = seed_srd_features(club)

    assert report.conflicts == []
    assert set(
        OptionFeature.objects.filter(club=club)
        .exclude(resource="")
        .values_list("edition", "name", "uses_kind", "resource")
    ) == {
        ("2014", "Rage", "table", "rage"),
        ("2014", "Bardic Inspiration", "ability", "bardic_inspiration"),
        ("2014", "Channel Divinity", "table", "channel_divinity"),
        ("2014", "Channel Divinity", "fixed", "channel_divinity"),
        ("2014", "Wild Shape", "fixed", "wild_shape"),
        ("2014", "Ki", "table", "focus_points"),
        ("2014", "Font of Magic", "table", "sorcery_points"),
        ("2024", "Rage", "table", "rage"),
        ("2024", "Bardic Inspiration", "ability", "bardic_inspiration"),
        ("2024", "Channel Divinity", "table", "channel_divinity"),
        ("2024", "Wild Shape", "table", "wild_shape"),
        ("2024", "Monk's Focus", "table", "focus_points"),
        ("2024", "Font of Magic", "table", "sorcery_points"),
    }
    assert (
        OptionFeature.objects.filter(
            club=club, edition="2024", name="Channel Divinity", resource="channel_divinity"
        ).count()
        == 2
    )


def test_reseed_fills_only_eligible_pool_fields(club):
    seed_default_options(club)
    seed_srd_features(club)
    features = OptionFeature.objects.filter(club=club)
    rage = features.get(name="Rage", edition="2024")
    font = features.get(name="Font of Magic", edition="2024")
    monk = features.get(name="Monk's Focus", edition="2024")
    wild_shape = features.get(name="Wild Shape", edition="2014")
    inspiration = features.get(name="Bardic Inspiration", edition="2024")
    cleric = features.get(name="Channel Divinity", edition="2024", character_class__name="Cleric")
    features.filter(pk__in=[rage.pk, font.pk, monk.pk, cleric.pk]).update(uses_kind="", resource="")
    changed_table = {"columns": ["Points"], "rows": [{"level": 2, "values": ["9"]}]}
    features.filter(pk=font.pk).update(level_table=changed_table)
    features.filter(pk=monk.pk).update(uses_kind="fixed", uses_count=3)
    features.filter(pk=cleric.pk).update(is_srd=False)
    features.filter(pk=wild_shape.pk).update(resource="")

    inspiration.resource = "focus_points"
    assert note_srd_edit(inspiration)
    inspiration.save(update_fields=["resource", "srd_edited"])
    features.filter(pk=inspiration.pk).update(resource="")

    preview = seed_srd_features(club, apply=False)
    assert preview.filled == 3
    rage.refresh_from_db()
    assert (rage.uses_kind, rage.resource) == ("", "")

    report = seed_srd_features(club)
    assert report.filled == 3
    assert report.conflicts == ["Class: Sorcerer / Font of Magic: A pool needs uses."]
    for row in (rage, font, monk, wild_shape, inspiration, cleric):
        row.refresh_from_db()
    assert (rage.uses_kind, rage.resource, rage.srd_edited) == ("table", "rage", False)
    assert (font.uses_kind, font.resource, font.level_table) == ("", "", changed_table)
    assert (monk.uses_kind, monk.uses_count, monk.resource) == ("fixed", 3, "focus_points")
    assert (wild_shape.uses_kind, wild_shape.uses_count, wild_shape.resource) == (
        "fixed",
        2,
        "wild_shape",
    )
    assert (inspiration.uses_kind, inspiration.resource, inspiration.srd_edited) == (
        "ability",
        "",
        True,
    )
    assert (cleric.uses_kind, cleric.resource) == ("", "")
    assert seed_srd_features(club).filled == 0


def test_seeded_sorcerer_shows_five_sorcery_points(club, player, login):
    seed_default_options(club)
    seed_srd_features(club, editions=("2024",))
    owner = Membership.objects.get(user=player, club=club)
    sorcerer = CharacterClass.objects.get(club=club, name="Sorcerer")
    character = caster(club, owner, [(sorcerer, 5)])
    play_copy = make_play_copy(character)

    client = login(player)
    sheet = client.get(reverse("characters:detail", args=[club.slug, character.pk]))
    play = client.get(reverse("play_tracker:play_copy", args=[club.slug, play_copy.pk]))

    assert sheet.status_code == play.status_code == 200
    assert "5 uses (Sorcery Points), long rest" in sheet.content.decode()
    box = next(box for box in play_copy.snapshot["boxes"] if box["label"] == "Font of Magic")
    assert (box["count"], box["resource"], box["kind"]) == (5, "sorcery_points", "feature_use")
    assert "Font of Magic" in play.content.decode()


@pytest.mark.story("U797")
def test_fresh_seed_sets_short_one_recharge(club):
    seed_default_options(club)
    report = seed_srd_features(club)

    assert report.conflicts == []
    assert set(
        OptionFeature.objects.filter(
            club=club, resource__in=["rage", "channel_divinity", "wild_shape"]
        ).values_list("edition", "resource", "recharge")
    ) == {
        ("2014", "rage", "long"),
        ("2014", "channel_divinity", "short_or_long"),
        ("2014", "wild_shape", "short_or_long"),
        ("2024", "rage", "short_one"),
        ("2024", "channel_divinity", "short_one"),
        ("2024", "wild_shape", "short_one"),
    }
    assert (
        OptionFeature.objects.filter(club=club, edition="2024", recharge="short_one").count() == 4
    )


@pytest.mark.story("U797")
def test_reseed_upgrades_only_unedited_srd_recharge(club):
    seed_default_options(club)
    seed_srd_features(club)
    features = OptionFeature.objects.filter(club=club, edition="2024")
    rage = features.get(name="Rage")
    wild_shape = features.get(name="Wild Shape")
    cleric = features.get(name="Channel Divinity", character_class__name="Cleric")
    paladin = features.get(name="Channel Divinity", character_class__name="Paladin")
    features.filter(pk=rage.pk).update(recharge="long")
    features.filter(pk=wild_shape.pk).update(recharge="short")
    features.filter(pk=cleric.pk).update(recharge="long", srd_edited=True)
    features.filter(pk=paladin.pk).update(recharge="long", is_srd=False)

    report = seed_srd_features(club)
    assert report.conflicts == []
    assert report.filled == 1
    assert "  Class: Barbarian: set recharge for Rage" in report.lines
    for row, recharge in (
        (rage, "short_one"),
        (wild_shape, "short"),
        (cleric, "long"),
        (paladin, "long"),
    ):
        row.refresh_from_db()
        assert row.recharge == recharge
    assert seed_srd_features(club).filled == 0
