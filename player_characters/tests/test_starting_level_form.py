"""New-character form: club starting level default, note, lock and server check."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U623"), pytest.mark.story("U624")]


def _create(club):
    return reverse("characters:create", kwargs={"club_slug": club.slug})


def _set(club, level, required):
    club.starting_level = level
    club.require_starting_level = required
    club.save()


def _post(client, club, **data):
    return client.post(_create(club), {"name": "Aria", **data})


def test_suggested_level_is_default_and_note(club, player, login):
    _set(club, 4, False)
    html = login(player).get(_create(club)).content.decode()
    assert "This club suggests level 4." in html
    assert 'value="4"' in html
    assert "readonly" not in html.split('name="level"')[1].split(">")[0]


def test_required_level_is_read_only_with_note(club, player, login):
    _set(club, 4, True)
    html = login(player).get(_create(club)).content.decode()
    assert "This club requires level 4 for new characters." in html
    tag = html.split('name="level"')[1].split(">")[0]
    assert "readonly" in tag
    assert "aria-describedby" in tag


def test_suggested_club_accepts_another_level(club, player, login):
    _set(club, 4, False)
    assert _post(login(player), club, level="9").status_code == 302
    assert Character.objects.get(name="Aria").level == 9


def test_required_club_accepts_the_club_level(club, player, login):
    _set(club, 4, True)
    assert _post(login(player), club, level="4").status_code == 302
    assert Character.objects.get(name="Aria").level == 4


@pytest.mark.parametrize("value", ["9", ""])
def test_required_club_rejects_other_or_blank_level(club, player, login, value):
    _set(club, 4, True)
    response = _post(login(player), club, level=value)
    assert response.status_code == 200
    html = response.content.decode()
    assert "This club requires level 4 for new characters." in html
    assert 'value="4"' in html
    assert not Character.objects.exists()


def test_edit_form_has_no_note_and_no_lock(club, player, character, login):
    _set(club, 4, True)
    character.level = 8
    character.save()
    url = reverse("characters:edit", kwargs={"club_slug": club.slug, "pk": character.pk})
    html = login(player).get(url).content.decode()
    assert "This club requires level" not in html
    assert "This club suggests level" not in html
    assert "readonly" not in html.split('name="level"')[1].split(">")[0]


def test_guided_step_two_uses_club_level(club, player, login):
    _set(club, 3, False)
    url = reverse("characters:guided_details", kwargs={"club_slug": club.slug})
    response = login(player).post(
        url,
        {"name": "Aria", "pronouns": "", "char_class": "", "species": "", "background": ""},
    )
    assert response.status_code == 302
    assert Character.objects.get(name="Aria").level == 3


def test_whitelist_character_gets_level_only_when_required(club, club_admin, login):
    url = reverse("accounts:whitelist", args=[club.slug])
    client = login(club_admin)
    client.post(url, {"email": "a@example.com", "character_name": "Plain"})
    assert Character.objects.get(name="Plain").level is None
    _set(club, 6, True)
    client.post(url, {"email": "b@example.com", "character_name": "Forced"})
    forced = Character.objects.get(name="Forced")
    assert forced.level == 6
    assert forced.owner == Membership.objects.get(user__email="b@example.com", club=club)
