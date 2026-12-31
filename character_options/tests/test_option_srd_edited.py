"""A club change to an SRD species, class or background sets srd_edited (U878)."""

import pytest
from django.urls import reverse

from character_options.models import Background, CharacterClass, Species
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features

pytestmark = [pytest.mark.django_db, pytest.mark.story("U878")]


@pytest.fixture
def seeded(club):
    seed_default_options(club)
    seed_srd_features(club, apply=True)
    return club


def _edit(login, admin, club, kind, row, data):
    url = reverse(
        "character_options:edit", kwargs={"club_slug": club.slug, "kind": kind, "pk": row.pk}
    )
    resp = login(admin).post(url, data)
    row.refresh_from_db()
    return resp


def _species(club):
    return Species.objects.for_club(club).filter(is_srd=True, speed__isnull=False).first()


def _same(row, **extra):
    data = {"name": row.name, "edition": row.edition}
    if isinstance(row, Species):
        data["sizes"] = row.sizes
        for field in (
            "speed",
            "usual_height_min_in",
            "usual_height_max_in",
            "usual_weight_min_lb",
            "usual_weight_max_lb",
        ):
            value = getattr(row, field)
            if value is not None:
                data[field] = value
    if isinstance(row, CharacterClass) and row.hit_die:
        data["hit_die"] = row.hit_die
    data.update(extra)
    return data


def test_species_rename_sets_flag(seeded, club, club_admin, login):
    row = _species(club)
    _edit(login, club_admin, club, "species", row, _same(row, name="Renamed"))
    assert row.srd_edited


def test_species_speed_sets_flag(seeded, club, club_admin, login):
    row = _species(club)
    _edit(login, club_admin, club, "species", row, _same(row, speed=row.speed + 5))
    assert row.srd_edited


def test_class_hit_die_sets_flag(seeded, club, club_admin, login):
    row = CharacterClass.objects.for_club(club).filter(is_srd=True, hit_die=8).first()
    _edit(login, club_admin, club, "classes", row, _same(row, hit_die=10))
    assert row.srd_edited


def test_background_edition_sets_flag(seeded, club, club_admin, login):
    row = Background.objects.for_club(club).filter(is_srd=True, edition="").first()
    _edit(login, club_admin, club, "backgrounds", row, _same(row, edition="2024"))
    assert row.srd_edited


def test_save_without_change_keeps_flag_off(seeded, club, club_admin, login):
    for row in Species.objects.for_club(club).filter(is_srd=True):
        _edit(login, club_admin, club, "species", row, _same(row))
        assert not row.srd_edited, row.name
    for row in CharacterClass.objects.for_club(club).filter(is_srd=True):
        _edit(login, club_admin, club, "classes", row, _same(row))
        assert not row.srd_edited, row.name


def test_portrait_set_alone_keeps_flag_off(seeded, club, club_admin, login):
    row = _species(club)
    _edit(login, club_admin, club, "species", row, _same(row, portrait_set="human"))
    assert not row.srd_edited


def test_non_srd_row_never_flagged(club, club_admin, login):
    row = Species.objects.create(club=club, name="Homebrew", speed=30)
    _edit(login, club_admin, club, "species", row, _same(row, speed=35))
    assert row.speed == 35 and not row.srd_edited


def test_flag_is_sticky(seeded, club, club_admin, login):
    row = _species(club)
    old = row.name
    _edit(login, club_admin, club, "species", row, _same(row, name="Renamed"))
    _edit(login, club_admin, club, "species", row, _same(row, name=old))
    assert row.srd_edited


def test_list_shows_edited_mark_and_credit(seeded, club, club_admin, login):
    row = _species(club)
    row.srd_edited = True
    row.save()
    url = reverse("character_options:list", kwargs={"club_slug": club.slug, "kind": "species"})
    html = login(club_admin).get(url).content.decode()
    assert html.count(">SRD, edited<") == 1
    assert html.count(">SRD<") == 10
    assert "This club has changed some of these entries." in html


def test_reseed_keeps_edited_class_and_species(seeded, club):
    cls = CharacterClass.objects.for_club(club).filter(is_srd=True).first()
    cls.hit_die = None
    cls.srd_edited = True
    cls.save()
    other = CharacterClass.objects.for_club(club).filter(is_srd=True).exclude(pk=cls.pk).first()
    other.hit_die = None
    other.save()
    sp = _species(club)
    sp.speed = None
    sp.sizes = []
    sp.srd_edited = True
    sp.save()
    report = seed_srd_features(club, apply=True)
    cls.refresh_from_db()
    other.refresh_from_db()
    sp.refresh_from_db()
    assert cls.hit_die is None
    assert other.hit_die is not None
    assert sp.speed is None and sp.sizes == []
    assert f"Class: {cls.name}" in report.kept_edited
    assert report.kept_edited.count(f"Species: {sp.name}") == 1
