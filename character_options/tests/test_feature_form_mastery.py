"""Club admins configure weapon mastery through the feature pages."""

import pytest

from character_options.models import CharacterClass, OptionFeature
from character_options.tests.test_feature_admin import post_data, url

pytestmark = [pytest.mark.django_db, pytest.mark.story("U856")]

CATEGORIES = ["simple_melee", "martial_melee"]
TABLE = "Level | Masteries\n1 | 2\n4 | 3"


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


def mastery_data(**extra):
    return post_data(
        **{
            "name": "Weapon Mastery",
            "choice_kind": "mastery",
            "choice_count": "2",
            "choice_count_kind": "table",
            "choice_from_weapons": CATEGORIES,
            "level_table": TABLE,
            **extra,
        }
    )


def test_admin_saves_and_edits_table_mastery(club, club_admin, login, fighter):
    client = login(club_admin)
    response = client.post(url("create", club, "classes", fighter), mastery_data())
    assert response.status_code == 302
    feature = OptionFeature.objects.get(character_class=fighter)
    assert feature.choice_kind == "mastery"
    assert feature.choice_count_kind == "table"
    assert feature.choice_count == 0
    assert feature.choice_from == CATEGORIES

    edit_url = url("edit", club, "classes", fighter, feature.pk)
    edit = client.get(edit_url)
    assert edit.status_code == 200
    html = edit.content.decode()
    assert '<option value="table" selected>' in html
    assert 'data-choice-for="mastery"' in html
    assert 'name="choice_from_weapons"' in html
    assert edit.context["form"]["choice_from_weapons"].value() == CATEGORIES
    assert client.post(edit_url, mastery_data(choice_count="0")).status_code == 302

    listing = client.get(url("list", club, "classes", fighter))
    assert listing.status_code == 200
    html = listing.content.decode()
    assert "Choose from the level table: Weapon mastery" in html
    assert "Weapon categories: Simple melee, Martial melee" in html


@pytest.mark.parametrize(
    ("level_table", "error"),
    [
        ("", "A table count needs at least one level table row."),
        ("Level | Masteries\n1 | many", "Each first column value must be a whole number"),
    ],
)
def test_admin_sees_invalid_mastery_table_error(
    club, club_admin, login, fighter, level_table, error
):
    response = login(club_admin).post(
        url("create", club, "classes", fighter), mastery_data(level_table=level_table)
    )
    assert response.status_code == 200
    assert error in response.content.decode()
    assert error in response.context["form"].errors["level_table"][0]
    assert not OptionFeature.objects.filter(character_class=fighter).exists()


def test_fixed_mastery_count_keeps_the_number_in_the_summary(club, club_admin, login, fighter):
    client = login(club_admin)
    data = mastery_data(choice_count_kind="fixed", choice_from_weapons=[], level_table="")
    assert client.post(url("create", club, "classes", fighter), data).status_code == 302
    listing = client.get(url("list", club, "classes", fighter))
    assert "Choose 2: Weapon mastery" in listing.content.decode()
