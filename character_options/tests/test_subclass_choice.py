"""New classes get a subclass choice, and the catch-up command (U408, U410)."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.urls import reverse

from character_options.models import CharacterClass, OptionFeature, Subclass
from character_options.services import (
    create_option,
    ensure_subclass_choice,
    seed_default_options,
)
from character_options.srd_seed import seed_srd_features


def _choices(klass):
    return OptionFeature.objects.filter(character_class=klass, choice_kind="subclass")


@pytest.mark.django_db
@pytest.mark.story("U408")
def test_create_option_adds_choice_with_class_edition(club):
    klass = create_option("classes", club, "Pugilist", edition="2014")
    feature = _choices(klass).get()
    assert feature.name == "Pugilist Subclass"
    assert (feature.level, feature.choice_count, feature.edition) == (3, 1, "2014")
    assert feature.is_active


@pytest.mark.django_db
@pytest.mark.story("U408")
def test_other_kinds_get_no_feature(club):
    create_option("species", club, "Elf")
    create_option("backgrounds", club, "Sage")
    assert not OptionFeature.objects.exists()


@pytest.mark.django_db
@pytest.mark.story("U408")
def test_site_form_creates_class_with_choice(club, club_admin, client):
    client.force_login(club_admin)
    url = reverse("character_options:create", kwargs={"club_slug": club.slug, "kind": "classes"})
    client.post(url, {"name": "Pugilist"})
    klass = CharacterClass.objects.get(club=club, name="Pugilist")
    assert _choices(klass).count() == 1


@pytest.mark.django_db
@pytest.mark.story("U408")
def test_turned_off_or_renamed_choice_is_not_added_again(club):
    klass = create_option("classes", club, "Pugilist")
    feature = _choices(klass).get()
    feature.is_active = False
    feature.name = "Fighting Style Path"
    feature.save()
    assert ensure_subclass_choice(klass) is None
    assert _choices(klass).count() == 1


@pytest.mark.django_db
@pytest.mark.story("U408")
def test_first_subclass_adds_choice_once(club, club_admin, client):
    klass = CharacterClass.objects.create(club=club, name="Bare")
    client.force_login(club_admin)
    url = reverse(
        "character_options:subclass_create", kwargs={"club_slug": club.slug, "class_pk": klass.pk}
    )
    client.post(url, {"name": "Brawler"})
    client.post(url, {"name": "Boxer"})
    assert Subclass.objects.filter(character_class=klass).count() == 2
    assert _choices(klass).count() == 1


@pytest.mark.django_db
@pytest.mark.story("U408")
def test_srd_seed_leaves_one_choice_per_edition(club):
    seed_default_options(club)
    seed_srd_features(club)
    seed_srd_features(club)
    fighter = CharacterClass.objects.get(club=club, name="Fighter")
    editions = list(_choices(fighter).values_list("edition", flat=True))
    assert len(editions) == len(set(editions)) >= 1


def _run(*args):
    out = StringIO()
    call_command("seed_subclass_choices", *args, stdout=out)
    return out.getvalue()


@pytest.mark.django_db
@pytest.mark.story("U410")
def test_command_dry_run_apply_and_twice(club):
    pugilist = CharacterClass.objects.create(club=club, name="Pugilist")
    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    out = _run("--club", club.slug)
    assert "DRY RUN" in out and "Would add 1" in out
    assert not _choices(pugilist).exists()
    out = _run("--club", club.slug, "--apply")
    assert "Added 1" in out
    assert _choices(pugilist).get().name == "Pugilist Subclass"
    assert not _choices(fighter).exists()
    assert "Added 0" in _run("--all", "--apply")
    assert _choices(pugilist).count() == 1
