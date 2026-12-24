"""The plain line on species, classes and backgrounds (U923)."""

import pytest
from django.urls import reverse

from character_options import defaults
from character_options.models import Background, CharacterClass, Species
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features

pytestmark = [pytest.mark.django_db, pytest.mark.story("U923")]

KINDS = {
    "species": (Species, defaults.DEFAULT_SPECIES, defaults.SPECIES_SUMMARIES),
    "classes": (CharacterClass, defaults.DEFAULT_CLASSES, defaults.CLASS_SUMMARIES),
    "backgrounds": (Background, defaults.DEFAULT_BACKGROUNDS, defaults.BACKGROUND_SUMMARIES),
}


def test_every_default_has_a_short_line():
    for _model, names, lines in KINDS.values():
        assert set(names) == set(lines)
        for line in lines.values():
            assert len(line.split()) <= 12
            assert len(line) <= 120


def test_seed_sets_lines_and_keeps_club_edits(club):
    seed_default_options(club)
    for model, _names, lines in KINDS.values():
        for row in model.objects.for_club(club):
            assert row.summary == lines[row.name]
    fighter = CharacterClass.objects.for_club(club).get(name="Fighter")
    fighter.summary = "Mine."
    fighter.save()
    seed_default_options(club)
    fighter.refresh_from_db()
    assert fighter.summary == "Mine."


def _create_url(club, kind):
    return reverse("character_options:create", kwargs={"club_slug": club.slug, "kind": kind})


@pytest.mark.parametrize("kind", list(KINDS))
def test_create_stores_summary(club, club_admin, login, kind):
    model = KINDS[kind][0]
    login(club_admin).post(_create_url(club, kind), {"name": "Newbie", "summary": "A line."})
    assert model.objects.for_club(club).get(name="Newbie").summary == "A line."
    login(club_admin).post(_create_url(club, kind), {"name": "Plain"})
    assert model.objects.for_club(club).get(name="Plain").summary == ""


def _edit_url(club, kind, row):
    return reverse(
        "character_options:edit", kwargs={"club_slug": club.slug, "kind": kind, "pk": row.pk}
    )


def test_edit_changes_summary_and_limits_length(club, club_admin, login):
    seed_default_options(club)
    row = Background.objects.for_club(club).get(name="Sage")
    client = login(club_admin)
    client.post(_edit_url(club, "backgrounds", row), {"name": "Sage", "summary": "New."})
    row.refresh_from_db()
    assert row.summary == "New."
    resp = client.post(_edit_url(club, "backgrounds", row), {"name": "Sage", "summary": "x" * 121})
    assert resp.status_code == 200
    row.refresh_from_db()
    assert row.summary == "New."


def test_edit_renders_summary_as_textarea(club, club_admin, login):
    seed_default_options(club)
    row = CharacterClass.objects.for_club(club).get(name="Fighter")
    client = login(club_admin)
    resp = client.get(_edit_url(club, "classes", row))
    html = resp.content.decode()
    assert "<textarea" in html
    assert 'name="summary"' in html


def test_edit_saves_multi_line_summary_as_one_line(club, club_admin, login):
    seed_default_options(club)
    row = Background.objects.for_club(club).get(name="Sage")
    client = login(club_admin)
    client.post(_edit_url(club, "backgrounds", row), {"name": "Sage", "summary": "a\nb  c"})
    row.refresh_from_db()
    assert row.summary == "a b c"


def test_summary_alone_does_not_mark_srd_edited(club, club_admin, login):
    seed_default_options(club)
    seed_srd_features(club, apply=True)
    row = CharacterClass.objects.for_club(club).get(name="Fighter")
    assert row.is_srd and not row.srd_edited
    data = {"name": row.name, "edition": row.edition, "summary": "Changed."}
    if row.hit_die:
        data["hit_die"] = row.hit_die
    login(club_admin).post(_edit_url(club, "classes", row), data)
    row.refresh_from_db()
    assert row.summary == "Changed."
    assert not row.srd_edited


def test_form_shows_the_field_as_page_and_modal(club, club_admin, login):
    seed_default_options(club)
    row = CharacterClass.objects.for_club(club).get(name="Fighter")
    client = login(club_admin)
    for extra in ({}, {"HTTP_HX_REQUEST": "true"}):
        resp = client.get(_edit_url(club, "classes", row), **extra)
        html = resp.content.decode()
        assert "Plain line" in html
        assert "One short line for a player who is new to D&amp;D." in html
