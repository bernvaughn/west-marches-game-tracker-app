"""One look: pet pages use the shared header, back link, status pill, date and empty panel."""

import pytest
from django.urls import reverse

from pets.models import Pet

pytestmark = pytest.mark.django_db


@pytest.fixture
def pet(character):
    return Pet.objects.create(
        character=character, name="Nutkin", kind="squirrel", symbol="@", value_cp=1000
    )


def _get(user, login, name, *args):
    return login(user).get(reverse(name, args=args))


@pytest.mark.story("U639")
def test_create_form_back_link_and_club_subtitle(club, game_master, login):
    html = _get(game_master, login, "pets:create", club.slug).content.decode()
    assert "wm-back-link" in html
    assert "Back to pets" in html
    assert "Award a pet to a character of Club A" in html
    assert "{{ club.name }}" not in html


@pytest.mark.story("U639")
def test_edit_remove_reassign_sell_back_links(club, game_master, player, pet, login):
    for name, who in (
        ("pets:edit", game_master),
        ("pets:remove", game_master),
        ("pets:reassign", game_master),
        ("pets:sell", player),
    ):
        html = _get(who, login, name, club.slug, pet.pk).content.decode()
        assert "wm-back-link" in html, name
        assert '<h2 class="h4' not in html, name
        assert html.count("<h1") == 1, name
    html = _get(player, login, "pets:sell", club.slug, pet.pk).content.decode()
    assert "Back to pets" in html
    assert f"?character={pet.character_id}" in html
    html = _get(game_master, login, "pets:edit", club.slug, pet.pk).content.decode()
    assert "Back to Nutkin" in html


@pytest.mark.story("U639")
def test_edit_page_renders_fields_and_saves(club, game_master, pet, login):
    client = login(game_master)
    url = reverse("pets:edit", args=[club.slug, pet.pk])
    assert 'name="name"' in client.get(url).content.decode()
    client.post(
        url,
        {
            "name": "Mittens",
            "kind": "squirrel",
            "symbol": "@",
            "description": "",
            "boon": "",
            "value_cp": 1000,
        },
    )
    pet.refresh_from_db()
    assert pet.name == "Mittens"


@pytest.mark.story("U641")
@pytest.mark.story("U640")
@pytest.mark.parametrize(
    ("status", "tone"),
    [("owned", "success"), ("removed", "danger"), ("sold", "neutral")],
)
def test_detail_status_pill_and_no_raw_badge(club, game_master, pet, login, status, tone):
    Pet.objects.filter(pk=pet.pk).update(status=status, sale_coins_cp=500, sale_percent=50)
    html = _get(game_master, login, "pets:detail", club.slug, pet.pk).content.decode()
    assert html.count(f"wm-badge--{tone}") == 1
    assert "badge bg-" not in html


@pytest.mark.story("U660")
def test_sheet_panel_without_active_pet_is_compact_empty(club, player, character, login):
    from django.template.loader import render_to_string

    html = render_to_string("pets/_sheet_panel.html", {"pet": None, "club": club})
    assert "wm-empty--compact" in html
    assert "No active pet" in html
