"""Tests for the SRD seeder's feature numbers: create, fill, skip and edition matching."""

import io
from types import SimpleNamespace

import pytest
from django.core.management import call_command

from character_options.models import CharacterClass, OptionFeature
from character_options.srd import SrdClass, SrdFeature
from character_options.srd_seed import seed_srd_features

pytestmark = [pytest.mark.django_db, pytest.mark.story("U453")]

TABLE = {"columns": ["Die"], "rows": [{"level": 1, "values": ["d6"]}]}


def _module(edition, features):
    return SimpleNamespace(CLASSES=(SrdClass("Monk", features=tuple(features)),), EDITION=edition)


def _focus(**kw):
    return SrdFeature("Focus", 1, "SRD text", **kw)


@pytest.fixture
def monk(club):
    return CharacterClass.objects.create(club=club, name="Monk")


def _use(monkeypatch, *modules):
    monkeypatch.setattr("character_options.srd_seed.iter_srd_modules", lambda: modules)


def _row(monk, club, **kw):
    kw.setdefault("name", "Focus")
    kw.setdefault("edition", "2024")
    kw.setdefault("is_srd", True)
    kw.setdefault("level", 1)
    return OptionFeature.objects.create(club=club, character_class=monk, **kw)


def _fake_2024():
    return _module(
        "2024",
        [
            _focus(uses_kind="proficiency", recharge="short"),
            SrdFeature("Energy", 1, "x", level_table=TABLE),
        ],
    )


def test_create_sets_numbers(club, monk, monkeypatch):
    _use(monkeypatch, _fake_2024())
    seed_srd_features(club)
    focus = OptionFeature.objects.get(club=club, name="Focus")
    assert (focus.uses_kind, focus.recharge) == ("proficiency", "short")
    assert OptionFeature.objects.get(club=club, name="Energy").level_table == TABLE


def test_fill_blank_srd_row(club, monk, monkeypatch):
    _use(monkeypatch, _fake_2024())
    row = _row(monk, club)
    report = seed_srd_features(club)
    row.refresh_from_db()
    assert (row.uses_kind, row.recharge) == ("proficiency", "short")
    assert report.filled == 1


def test_skip_when_one_field_set(club, monk, monkeypatch):
    _use(monkeypatch, _fake_2024())
    row = _row(monk, club, recharge="long")
    report = seed_srd_features(club)
    row.refresh_from_db()
    assert (row.uses_kind, row.recharge) == ("", "long")
    assert report.filled == 0


def test_skip_non_srd_row(club, monk, monkeypatch):
    _use(monkeypatch, _fake_2024())
    row = _row(monk, club, is_srd=False)
    report = seed_srd_features(club)
    row.refresh_from_db()
    assert row.uses_kind == ""
    assert report.filled == 0


def test_fill_changes_only_the_numbers(club, monk, monkeypatch):
    _use(monkeypatch, _fake_2024())
    row = _row(monk, club, name="FOCUS", description="Mine", level=3)
    seed_srd_features(club)
    row.refresh_from_db()
    assert (row.name, row.description, row.level) == ("FOCUS", "Mine", 3)
    assert row.uses_kind == "proficiency"


def test_dry_run_changes_nothing(club, monk, monkeypatch):
    _use(monkeypatch, _fake_2024())
    row = _row(monk, club)
    report = seed_srd_features(club, apply=False)
    row.refresh_from_db()
    assert report.filled == 1
    assert row.uses_kind == ""


def test_edition_matching(club, monk, monkeypatch):
    _use(
        monkeypatch,
        _fake_2024(),
        _module("2014", [_focus(uses_kind="fixed", uses_count=2)]),
    )
    new = _row(monk, club)
    old = _row(monk, club, edition="2014")
    both = _row(monk, club, edition="both")
    seed_srd_features(club, editions=("2024", "2014"))
    new.refresh_from_db()
    old.refresh_from_db()
    both.refresh_from_db()
    assert (new.uses_kind, new.uses_count) == ("proficiency", 0)
    assert (old.uses_kind, old.uses_count) == ("fixed", 2)
    assert both.uses_kind == ""


def test_bad_value_is_a_conflict(club, monk, monkeypatch):
    _use(monkeypatch, _module("2024", [_focus(uses_kind="fixed", uses_count=0)]))
    row = _row(monk, club)
    report = seed_srd_features(club)
    row.refresh_from_db()
    assert row.uses_kind == ""
    assert report.filled == 0
    assert any("Focus" in c for c in report.conflicts)


def test_command_prints_filled(club, monk, monkeypatch):
    _use(monkeypatch, _fake_2024())
    _row(monk, club)
    out = io.StringIO()
    call_command("seed_srd_features", "--club", club.slug, "--apply", stdout=out)
    assert "Filled numbers: 1" in out.getvalue()
