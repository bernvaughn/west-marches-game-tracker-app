"""A reseed keeps a renamed or moved SRD row and adds no second copy (UPRNUM)."""

from io import StringIO

import pytest
from django.core.management import call_command

from accounts.club_seeding import seed_new_club
from character_options.models import Feat, OptionFeature, Subclass
from character_options.srd_edits import note_srd_edit
from character_options.srd_seed import seed_srd_features

pytestmark = [pytest.mark.django_db, pytest.mark.story("UPRNUM")]


@pytest.fixture
def seeded(club):
    seed_new_club(club)
    seed_srd_features(club)
    return club


def edit(obj, **values):
    for key, value in values.items():
        setattr(obj, key, value)
    note_srd_edit(obj)
    obj.save()


def test_unrenamed_club_second_run_adds_nothing(seeded):
    first = seed_srd_features(seeded)
    second = seed_srd_features(seeded)
    assert second.total_added == 0
    assert second.kept_edited == first.kept_edited


def test_renamed_subclass_feature_and_feat_get_no_copy(seeded):
    hunter = Subclass.objects.get(club=seeded, name="Hunter", edition="2024")
    count = hunter.features.count()
    frenzy = OptionFeature.objects.get(
        club=seeded, name="Frenzy", edition="2024", subclass__name__startswith="Path of the"
    )
    alert = Feat.objects.get(club=seeded, name="Alert", edition="2024")
    edit(hunter, name="Monster Hunter")
    edit(frenzy, name="Battle Frenzy")
    edit(alert, name="Watchful")
    report = seed_srd_features(seeded)
    assert [line for line in report.lines if "added" in line] == []
    assert Subclass.objects.filter(club=seeded, name="Hunter", edition="2024").count() == 0
    assert OptionFeature.objects.filter(club=seeded, name="Frenzy", edition="2024").count() == 0
    assert Feat.objects.filter(club=seeded, name="Alert", edition="2024").count() == 0
    assert Subclass.objects.get(pk=hunter.pk).features.count() == count
    text = "\n".join(report.lines)
    for name in ("Monster Hunter", "Battle Frenzy", "Watchful"):
        assert "kept renamed SRD" in text and name in text
    assert len(report.kept_edited) >= 3


def test_moved_subclass_is_edited_and_not_copied(seeded):
    evoker = Subclass.objects.get(club=seeded, name="Evoker", edition="2024")
    edit(evoker, edition="2014")
    evoker.refresh_from_db()
    assert evoker.srd_edited
    report = seed_srd_features(seeded)
    assert report.total_added == 0
    assert Subclass.objects.filter(club=seeded, name="Evoker").count() == 1


def test_missing_same_name_subclass_in_other_edition_is_still_added(seeded):
    Subclass.objects.get(club=seeded, name="Champion", edition="2014").delete()
    report = seed_srd_features(seeded)
    assert report.added["subclasses"] == 1
    assert Subclass.objects.filter(club=seeded, name="Champion").count() == 2


def test_two_renamed_features_at_one_level_add_nothing_and_report_both(seeded):
    parent = Subclass.objects.get(club=seeded, name="Evoker", edition="2024")
    rows = list(parent.features.filter(level=parent.features.first().level))
    assert len(rows) >= 1
    for row in rows:
        edit(row, name=f"Mine {row.pk}")
    report = seed_srd_features(seeded)
    assert report.added["features"] == 0
    text = "\n".join(report.lines)
    for row in rows:
        assert f"Mine {row.pk}" in text


def test_command_reports_renamed_row(seeded):
    edit(Feat.objects.get(club=seeded, name="Alert", edition="2024"), name="Watchful")
    out = StringIO()
    call_command("seed_srd_features", "--club", seeded.slug, "--apply", stdout=out)
    assert "kept renamed SRD feat Watchful (SRD name Alert)" in out.getvalue()
    assert Feat.objects.filter(club=seeded, name="Alert", edition="2024").count() == 0
