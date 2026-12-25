"""Tests for the seed_srd_feature_spells catch-up command."""

import datetime
import io

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from accounts.models import Club
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features
from core.catch_up import missing_for
from core.models import ClubCatchUp
from spells.models import FeatureSpell
from spells.srd_seed import seed_srd_spells

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1554")]


@pytest.fixture
def old_club(club):
    seed_default_options(club)
    seed_srd_spells(club)
    seed_srd_features(club)
    Club.objects.filter(pk=club.pk).update(
        created=datetime.datetime(2026, 1, 1, tzinfo=datetime.UTC)
    )
    club.refresh_from_db()
    return club


def _run(club, **kwargs):
    out = io.StringIO()
    call_command("seed_srd_feature_spells", club=club.slug, stdout=out, **kwargs)
    return out.getvalue()


def _grants(club):
    return FeatureSpell.objects.filter(feature__club=club)


def test_dry_run_writes_nothing(old_club):
    text = _run(old_club)
    assert "DRY RUN" in text
    assert not _grants(old_club).exists()
    assert not ClubCatchUp.objects.filter(club=old_club, key="srd_feature_spells").exists()
    assert "srd_feature_spells" in [e.key for e in missing_for(old_club)]


def test_apply_adds_grants_and_records_the_catch_up(old_club):
    _run(old_club, apply=True)
    assert _grants(old_club).filter(option__name="Drow").exists()
    assert ClubCatchUp.objects.filter(club=old_club, key="srd_feature_spells").exists()
    assert "srd_feature_spells" not in [e.key for e in missing_for(old_club)]


def test_second_run_skips_and_force_fills_only_empty_slots(old_club):
    _run(old_club, apply=True)
    count = _grants(old_club).count()
    drow = _grants(old_club).filter(option__name="Drow")
    feature = drow.first().feature
    drow.delete()
    assert "Skipped" in _run(old_club, apply=True)
    assert _grants(old_club).count() < count
    _run(old_club, apply=True, force=True)
    assert _grants(old_club).count() == count
    assert _grants(old_club).filter(feature=feature, option__name="Drow").exists()


def test_force_keeps_a_slot_the_club_changed(old_club):
    _run(old_club, apply=True)
    grant = _grants(old_club).filter(option__name="Drow").first()
    others = (
        _grants(old_club).filter(option=grant.option, feature=grant.feature).exclude(pk=grant.pk)
    )
    others.delete()
    _run(old_club, apply=True, force=True)
    assert _grants(old_club).filter(option=grant.option, feature=grant.feature).count() == 1


def test_unknown_slug_raises():
    with pytest.raises(CommandError):
        call_command("seed_srd_feature_spells", club="no-such-club")
