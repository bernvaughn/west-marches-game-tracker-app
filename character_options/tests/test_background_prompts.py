"""Club admins manage the prompts on each background."""

import pytest
from django.urls import reverse

from character_options.forms import OptionForm
from character_options.models import Background, CharacterClass, Species

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2420")]

PROMPTS = {
    "personality_traits_prompts": "What habit stayed with you?",
    "ideals_prompts": "What matters most?",
    "bonds_prompts": "Who do you miss?",
    "flaws_prompts": "What tempts you?",
}


def _edit(club, row, kind="backgrounds"):
    return reverse(
        "character_options:edit", kwargs={"club_slug": club.slug, "kind": kind, "pk": row.pk}
    )


@pytest.mark.parametrize("modal", [False, True])
def test_admin_edits_prompts(club, club_admin_client, modal):
    row = Background.objects.create(club=club, name="Soldier", is_srd=True)
    url = _edit(club, row)
    headers = {"HX-Request": "true"} if modal else {}
    data = {key: f"  {line} \r\n  \r\n Why? " for key, line in PROMPTS.items()}
    response = club_admin_client.post(
        url, {"name": row.name, "edition": row.edition, **data}, headers=headers
    )
    assert response.status_code == (204 if modal else 302)
    row.refresh_from_db()
    assert not row.srd_edited
    html = club_admin_client.get(url, headers=headers).content.decode()
    assert "Idea prompts for players" in html
    for key, line in PROMPTS.items():
        assert getattr(row, key) == f"{line}\nWhy?"
        assert f'aria-describedby="id_{key}_helptext"' in html
        assert getattr(row, key) in html


def test_create_and_clear_prompts(club, club_admin_client):
    url = reverse(
        "character_options:create", kwargs={"club_slug": club.slug, "kind": "backgrounds"}
    )
    club_admin_client.post(url, {"name": "Sailor", **PROMPTS})
    row = Background.objects.for_club(club).get(name="Sailor")
    assert row.bonds_prompts == PROMPTS["bonds_prompts"]
    form = OptionForm(
        {"name": row.name, "bonds_prompts": ""}, club=club, kind_slug="backgrounds", instance=row
    )
    assert form.is_valid()
    form.save()
    row.refresh_from_db()
    assert row.bonds_prompts == ""


@pytest.mark.parametrize("value, error", [("why?\n" * 6, "5"), ("a" * 201, "200")])
def test_invalid_prompts(club, club_admin_client, value, error):
    row = Background.objects.create(club=club, name="Sage")
    response = club_admin_client.post(_edit(club, row), {"name": row.name, "ideals_prompts": value})
    assert error in response.context["form"].errors["ideals_prompts"][0]
    row.refresh_from_db()
    assert row.ideals_prompts == ""


def test_gm_cannot_edit_prompts(club, game_master, login):
    row = Background.objects.create(club=club, name="Guard", bonds_prompts="Who stayed?")
    client = login(game_master)
    url = _edit(club, row)
    assert client.get(url).status_code == 404
    assert client.post(url, {"name": row.name, **PROMPTS}).status_code == 404
    row.refresh_from_db()
    assert row.bonds_prompts == "Who stayed?"


@pytest.mark.parametrize("kind, model", [("species", Species), ("classes", CharacterClass)])
def test_other_options_omit_prompts(club, club_admin_client, kind, model):
    row = model.objects.create(club=club, name="Custom")
    response = club_admin_client.get(_edit(club, row, kind))
    assert PROMPTS.keys().isdisjoint(response.context["form"].fields)


def test_prompt_lines():
    row = Background(flaws_prompts="  First   \r\n\n   \n Second ")
    assert row.prompt_lines("flaws") == ["First", "Second"]
