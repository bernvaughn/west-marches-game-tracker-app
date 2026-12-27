"""The feature editor folds Grants, Choice, Uses, Table and Effects."""

import re

import pytest
from django.urls import reverse

from character_options.models import CharacterClass, OptionFeature

FOLDS = ["grants", "choice", "uses", "table", "effects"]


@pytest.fixture
def source(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


def create_url(club, source):
    return reverse("character_options:feature_create", args=[club.slug, "classes", source.pk])


def edit_url(club, feature):
    return reverse(
        "character_options:feature_edit",
        args=[club.slug, "classes", feature.character_class_id, feature.pk],
    )


def fold_tag(html, name):
    return re.search(rf'<details[^>]*id="feature-{name}"[^>]*>', html).group(0)


def open_folds(html):
    return {name for name in FOLDS if " open" in fold_tag(html, name)}


def summary(html, name):
    block = html.split(f'id="feature-{name}"', 1)[1]
    return re.search(r'<span class="h5 mb-0">(.*?)</span>', block).group(1)


@pytest.mark.story("U2331")
def test_new_feature_has_five_closed_folds(club_admin_client, club, source):
    html = club_admin_client.get(create_url(club, source)).content.decode()
    assert open_folds(html) == set()
    assert [summary(html, n) for n in FOLDS] == [
        "Grants: none",
        "Choice: none",
        "Uses: none",
        "Table: none",
        "Effects: none",
    ]


@pytest.mark.story("U2331")
def test_choice_and_uses_open_and_the_rest_stay_closed(club_admin_client, club, source):
    feature = OptionFeature.objects.create(
        club=club,
        character_class=source,
        name="Pick",
        level=1,
        choice_kind="skill",
        choice_count=2,
        uses_kind="proficiency",
        recharge="long",
    )
    html = club_admin_client.get(edit_url(club, feature)).content.decode()
    assert open_folds(html) == {"choice", "uses"}
    assert summary(html, "choice") == "Choice: Skill, pick 2"
    assert summary(html, "uses") == "Uses: Proficiency bonus, Long rest"


@pytest.mark.story("U2331")
def test_grants_and_table_summaries(club_admin_client, club, source):
    feature = OptionFeature.objects.create(
        club=club,
        character_class=source,
        name="Trained",
        level=1,
        grants_skills=["stealth", "arcana", "athletics", "acrobatics"],
        grants_saves=["dexterity"],
        level_table={
            "columns": ["Dice"],
            "rows": [{"level": 1, "values": ["1d6"]}, {"level": 3, "values": ["2d6"]}],
        },
    )
    html = club_admin_client.get(edit_url(club, feature)).content.decode()
    assert open_folds(html) == {"grants", "table"}
    assert summary(html, "grants").endswith("and 2 more")
    assert summary(html, "table") == "Table: 2 levels"


@pytest.mark.story("U2331")
def test_error_in_a_closed_fold_opens_it(club_admin_client, club, source):
    data = {"name": "Bad", "level": 1, "uses_kind": "fixed", "uses_count": 0}
    response = club_admin_client.post(create_url(club, source), data)
    assert response.status_code == 200
    html = response.content.decode()
    assert "uses" in open_folds(html)
    assert "text-danger" in html.split('id="feature-uses"', 1)[1]


@pytest.mark.story("U2331")
def test_values_in_a_closed_fold_still_save(club_admin_client, club, source):
    data = {"name": "Saved", "level": 1, "grants_saves": ["wisdom"]}
    response = club_admin_client.post(create_url(club, source), data)
    assert response.status_code == 302
    assert OptionFeature.objects.get(name="Saved").grants_saves == ["wisdom"]
