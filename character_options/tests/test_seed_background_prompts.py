"""Default background prompts for new and existing clubs."""

from datetime import UTC, datetime
from io import StringIO

import pytest
from django.core.management import call_command

from character_options.background_prompts import BACKGROUND_PROMPTS, prompt_text
from character_options.defaults import DEFAULT_BACKGROUNDS
from character_options.models import PROMPT_FIELDS, Background
from character_options.services import seed_default_options
from core.models import ClubCatchUp

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2423")]


def _run(*args):
    out = StringIO()
    call_command("seed_background_prompts", *args, stdout=out)
    return out.getvalue()


def _report(club):
    out = StringIO()
    call_command("catch_up_report", "--club", club.slug, stdout=out)
    return out.getvalue()


def test_prompt_collections():
    assert len(BACKGROUND_PROMPTS) == 16
    assert set(BACKGROUND_PROMPTS) == set(DEFAULT_BACKGROUNDS)
    for name, fields in BACKGROUND_PROMPTS.items():
        assert fields.keys() == PROMPT_FIELDS.keys()
        seen = set()
        for field, questions in fields.items():
            assert isinstance(questions, tuple)
            assert 2 <= len(questions) <= 3
            assert prompt_text(name, field) == "\n".join(questions)
            for question in questions:
                assert question.strip() and len(question) <= 200
                assert question not in seen
                seen.add(question)
    assert prompt_text("Beekeeper", "ideals") == ""


def test_seed_creates_prompts_for_every_default(club):
    seed_default_options(club)
    rows = Background.objects.for_club(club)
    assert rows.count() == 16
    for row in rows:
        for field in PROMPT_FIELDS:
            assert row.prompt_lines(field) == list(BACKGROUND_PROMPTS[row.name][field])


def test_catch_up_fills_old_club_and_clears_report_entry(club, other_club):
    club.created = datetime(2026, 1, 1, tzinfo=UTC)
    club.save(update_fields=["created"])
    for name in DEFAULT_BACKGROUNDS:
        Background.objects.create(club=club, name=name)
    other = Background.objects.create(club=other_club, name="Sage")
    command = f"seed_background_prompts --club {club.slug} --apply"
    assert command in _report(club)

    _run("--club", club.slug, "--apply")

    for row in Background.objects.for_club(club):
        for field, column in PROMPT_FIELDS.items():
            assert getattr(row, column) == prompt_text(row.name, field)
    assert ClubCatchUp.objects.filter(club=club, key="background_prompts").exists()
    assert command not in _report(club)
    other.refresh_from_db()
    assert other.ideals_prompts == ""
    assert not ClubCatchUp.objects.filter(club=other_club, key="background_prompts").exists()


def test_seed_skips_existing_row_and_catch_up_keeps_edits(club):
    edited = "  Who trained you?\nWho stayed behind?  "
    row = Background.objects.create(
        club=club, name="sOLDIER", bonds_prompts=edited, flaws_prompts="  "
    )
    seed_default_options(club)
    row.refresh_from_db()
    assert row.ideals_prompts == ""

    _run("--club", club.slug, "--apply")
    row.refresh_from_db()
    assert row.bonds_prompts == edited
    for field in ("personality_traits", "ideals", "flaws"):
        assert getattr(row, PROMPT_FIELDS[field]) == prompt_text("Soldier", field)


def test_preview_repeat_and_custom_background(club, other_club):
    sage = Background.objects.create(club=club, name="Sage")
    custom = Background.objects.create(club=other_club, name="Beekeeper")
    before = list(Background.objects.values())

    assert "Sage: would fill" in _run("--all")
    assert list(Background.objects.values()) == before
    assert not ClubCatchUp.objects.filter(key="background_prompts").exists()

    assert "Sage: filled" in _run("--all", "--apply")
    sage.refresh_from_db()
    assert sage.ideals_prompts == prompt_text("Sage", "ideals")
    custom.refresh_from_db()
    assert all(getattr(custom, column) == "" for column in PROMPT_FIELDS.values())
    first = list(Background.objects.values())
    assert "Sage: already has prompts" in _run("--all", "--apply")
    assert list(Background.objects.values()) == first
    assert ClubCatchUp.objects.filter(key="background_prompts").count() == 2
