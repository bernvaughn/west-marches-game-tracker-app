"""Tests for the rules edition on the character options admin pages."""

import pytest
from django.urls import reverse

from character_options.models import (
    Background,
    CharacterClass,
    Feat,
    OptionFeature,
    Species,
    Subclass,
)

STORY = pytest.mark.story("U370")
BASIC = ("species", "classes", "backgrounds")


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


def option_url(name, club, kind, *args):
    return reverse(f"character_options:{name}", args=[club.slug, kind, *args])


def sub_url(name, club, fighter, *args):
    return reverse(f"character_options:subclass_{name}", args=[club.slug, fighter.pk, *args])


def feat_url(name, club, *args):
    return reverse(f"character_options:feat_{name}", args=[club.slug, *args])


def feature_url(name, club, fighter, *args):
    return reverse(
        f"character_options:feature_{name}", args=[club.slug, "classes", fighter.pk, *args]
    )


def feature_data(**extra):
    data = {"name": "Second Wind", "level": "1", "description": "", "choice_count": "0"}
    data.update(extra)
    return data


@pytest.fixture
def create_pages(club, fighter):
    return {
        "option": option_url("create", club, "species"),
        "subclass": sub_url("create", club, fighter),
        "feat": feat_url("create", club),
        "feature": feature_url("create", club, fighter),
    }


@pytest.mark.django_db
@STORY
@pytest.mark.parametrize("page", ["option", "subclass", "feat", "feature"])
def test_create_pages_show_edition_select(club, club_admin, login, create_pages, page):
    html = login(club_admin).get(create_pages[page]).content.decode()
    assert 'name="edition"' in html
    assert "Both editions" in html
    assert "Existing characters keep what they have." in html
    assert '<option value="" selected>' in html


@pytest.mark.django_db
@STORY
@pytest.mark.parametrize(
    "kind,model", [("species", Species), ("classes", CharacterClass), ("backgrounds", Background)]
)
def test_option_edition_set_and_change(club, club_admin, login, kind, model):
    c = login(club_admin)
    c.post(option_url("create", club, kind), {"name": "Thing"})
    obj = model.objects.get(name="Thing")
    assert obj.edition == ""
    c.post(option_url("edit", club, kind, obj.pk), {"name": "Thing", "edition": "2014"})
    obj.refresh_from_db()
    assert obj.edition == "2014"
    c.post(option_url("edit", club, kind, obj.pk), {"name": "Thing", "edition": "2024"})
    obj.refresh_from_db()
    assert obj.edition == "2024"


@pytest.mark.django_db
@STORY
def test_subclass_edition_set_and_change(club, club_admin, login, fighter):
    c = login(club_admin)
    c.post(sub_url("create", club, fighter), {"name": "Champion", "edition": "2014"})
    obj = Subclass.objects.get(name="Champion")
    assert obj.edition == "2014"
    c.post(sub_url("edit", club, fighter, obj.pk), {"name": "Champion", "edition": "2024"})
    obj.refresh_from_db()
    assert obj.edition == "2024"


@pytest.mark.django_db
@STORY
def test_feat_edition_set_and_change(club, club_admin, login):
    c = login(club_admin)
    c.post(feat_url("create", club), {"name": "Grappler", "edition": "2014", "category": "general"})
    obj = Feat.objects.get(name="Grappler")
    assert obj.edition == "2014"
    c.post(
        feat_url("edit", club, obj.pk),
        {"name": "Grappler", "edition": "2024", "category": "general"},
    )
    obj.refresh_from_db()
    assert obj.edition == "2024"


@pytest.mark.django_db
@STORY
def test_feature_edition_set_and_change(club, club_admin, login, fighter):
    c = login(club_admin)
    c.post(feature_url("create", club, fighter), feature_data(edition="2014"))
    obj = OptionFeature.objects.get(name="Second Wind")
    assert obj.edition == "2014"
    c.post(feature_url("edit", club, fighter, obj.pk), feature_data(edition="2024"))
    obj.refresh_from_db()
    assert obj.edition == "2024"


@pytest.mark.django_db
@STORY
def test_same_name_in_2024_saves_and_clashes_are_refused(club, club_admin, login, fighter):
    Subclass.objects.create(club=club, character_class=fighter, name="Champion", edition="2014")
    Feat.objects.create(club=club, name="Grappler", category="general", edition="2014")
    OptionFeature.objects.create(
        club=club, character_class=fighter, name="Second Wind", edition="2014"
    )
    c = login(club_admin)
    sub = {"name": "Champion", "edition": "2024"}
    feat = {"name": "Grappler", "edition": "2024", "category": "general"}
    c.post(sub_url("create", club, fighter), sub)
    c.post(feat_url("create", club), feat)
    c.post(feature_url("create", club, fighter), feature_data(edition="2024"))
    assert Subclass.objects.filter(name="Champion").count() == 2
    assert Feat.objects.filter(name="Grappler").count() == 2
    assert OptionFeature.objects.filter(name="Second Wind").count() == 2
    for edition in ("2014", ""):
        c.post(sub_url("create", club, fighter), {**sub, "edition": edition})
        c.post(feat_url("create", club), {**feat, "edition": edition})
        c.post(feature_url("create", club, fighter), feature_data(edition=edition))
    assert Subclass.objects.filter(name="Champion").count() == 2
    assert Feat.objects.filter(name="Grappler").count() == 2
    assert OptionFeature.objects.filter(name="Second Wind").count() == 2
    new24 = Subclass.objects.get(name="Champion", edition="2024")
    c.post(sub_url("edit", club, fighter, new24.pk), {**sub, "edition": "2014"})
    new24.refresh_from_db()
    assert new24.edition == "2024"


@pytest.mark.django_db
@STORY
def test_species_names_stay_unique_across_editions(club, club_admin, login):
    Species.objects.create(club=club, name="Orc", edition="2014")
    login(club_admin).post(
        option_url("create", club, "species"), {"name": "Orc", "edition": "2024"}
    )
    assert Species.objects.filter(name="Orc").count() == 1


@pytest.mark.django_db
@STORY
def test_list_pages_show_edition_badges(club, club_admin, login, fighter):
    Species.objects.create(club=club, name="Elf", edition="2014")
    Species.objects.create(club=club, name="Orc", edition="2024", is_active=False)
    Species.objects.create(club=club, name="Human")
    Subclass.objects.create(club=club, character_class=fighter, name="Champion", edition="2014")
    Feat.objects.create(club=club, name="Grappler", category="general", edition="2024")
    OptionFeature.objects.create(club=club, character_class=fighter, name="Rage", edition="2024")
    OptionFeature.objects.create(club=club, character_class=fighter, name="Surge")
    c = login(club_admin)
    html = c.get(option_url("list", club, "species")).content.decode()
    assert html.count("wm-edition-badge") == 2
    assert ">2014</span>" in html and ">2024</span>" in html
    assert "Archived" in html
    pages = [
        sub_url("list", club, fighter),
        feat_url("list", club),
        feature_url("list", club, fighter),
    ]
    for page in pages:
        assert c.get(page).content.decode().count("wm-edition-badge") == 1
