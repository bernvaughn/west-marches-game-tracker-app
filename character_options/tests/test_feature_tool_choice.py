"""Rules and admin form for the tool and skill_tool choice kinds."""

import pytest
from django.urls import reverse

from character_options import rules
from character_options.models import OptionFeature, Species

pytestmark = [pytest.mark.django_db, pytest.mark.story("U839")]


def errors(kind, choice_from):
    found = {}
    rules._choice_errors(
        {"choice_kind": kind, "choice_count": 1, "choice_from": choice_from}, found
    )
    return found


def test_rules_accept_and_refuse_keys():
    assert errors("tool", ["thieves_tools"]) == {}
    assert errors("tool", []) == {}
    assert "choice_from" in errors("tool", ["stealth"])
    assert errors("skill_tool", ["stealth", "thieves_tools"]) == {}
    assert "choice_from" in errors("skill_tool", ["nonsense"])
    assert rules.choice_key_label("thieves_tools") == "Thieves' Tools"
    assert rules.choice_key_label("stealth") == "Stealth"


def test_admin_form_saves_and_shows_a_skill_tool_feature(club, club_admin, login):
    species = Species.objects.create(club=club, name="Khoravar")
    client = login(club_admin)
    create = reverse("character_options:feature_create", args=[club.slug, "species", species.pk])
    response = client.post(
        create,
        {
            "name": "Skill Versatility",
            "level": "1",
            "description": "Pick",
            "choice_kind": "skill_tool",
            "choice_count": "1",
            "choice_from_skills": ["stealth"],
            "choice_from_tools": ["thieves_tools"],
        },
    )
    assert response.status_code in (200, 302)
    feature = OptionFeature.objects.get(species=species)
    assert feature.choice_from == ["stealth", "thieves_tools"]
    edit = reverse(
        "character_options:feature_edit", args=[club.slug, "species", species.pk, feature.pk]
    )
    html = client.get(edit).content.decode()
    assert html.count("checked") >= 2
    assert 'data-choice-for="tool skill_tool"' in html
