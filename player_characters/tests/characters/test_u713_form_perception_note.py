import pytest
from django.urls import reverse

from player_characters.character_forms import CharacterForm
from player_characters.views.character_guided import GuidedCharacterForm

NOTE = "Passive Perception and initiative are worked out on the sheet."


def url(name, club, pk=None):
    kw = {"club_slug": club.slug}
    if pk is not None:
        kw["pk"] = pk
    return reverse(name, kwargs=kw)


@pytest.mark.story("U713")
def test_create_page_has_note_not_field(club, login, player):
    r = login(player).get(url("characters:create", club))
    html = r.content.decode()
    assert r.status_code == 200
    assert 'name="perception_bonus"' not in html
    assert NOTE in html


@pytest.mark.story("U713")
def test_edit_page_has_note_not_field(club, login, player, character):
    r = login(player).get(url("characters:edit", club, character.pk))
    html = r.content.decode()
    assert r.status_code == 200
    assert 'name="perception_bonus"' not in html
    assert NOTE in html


@pytest.mark.story("U713")
def test_edit_post_keeps_stored_bonus(club, login, player, character):
    character.perception_bonus = 4
    character.save()
    r = login(player).post(
        url("characters:edit", club, character.pk),
        {"name": "Renamed", "perception_bonus": "9"},
    )
    assert r.status_code == 302
    character.refresh_from_db()
    assert character.perception_bonus == 4


@pytest.mark.story("U713")
def test_form_fields():
    assert "perception_bonus" not in CharacterForm.Meta.fields
    assert len(GuidedCharacterForm.Meta.fields) == 5


@pytest.mark.story("U713")
def test_site_admin_keeps_field(login, site_admin, character):
    r = login(site_admin).get(
        reverse("admin:player_characters_character_change", args=[character.pk])
    )
    assert 'name="perception_bonus"' in r.content.decode()
