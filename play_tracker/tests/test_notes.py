"""Notes and conditions on a play copy."""

import pytest
from django.urls import reverse
from django.utils import timezone

from play_tracker.models import PlayCopy, PlayCopyChange
from play_tracker.tests import factories

pytestmark = [pytest.mark.django_db, pytest.mark.story("U767")]

XSS = "<script>alert(1)</script><b>x</b>"


@pytest.fixture
def copy(club, player, character):
    return factories.make_play_copy(character)


def _url(club, copy):
    return reverse("play_tracker:notes", args=[club.slug, copy.pk])


def _page(club, copy):
    return reverse("play_tracker:play_copy", args=[club.slug, copy.pk])


def _post(client, club, copy, data, **extra):
    return client.post(_url(club, copy), data, **extra)


def test_owner_saves_without_js(club, copy, login, player):
    client = login(player)
    response = _post(
        client, club, copy, {"notes": "Hello", "conditions": ["Poisoned"], "new_condition": "Prone"}
    )
    assert response.status_code == 303
    assert response["Location"].endswith(_page(club, copy) + "?tab=notes#pc-notes")
    copy.refresh_from_db()
    assert copy.notes == "Hello" and copy.conditions == ["Poisoned", "Prone"]
    page = client.get(_page(club, copy)).content.decode()
    assert "Hello" in page and "Poisoned" in page and "Prone" in page
    assert PlayCopyChange.objects.filter(play_copy=copy).count() == 0


def test_json_answer(club, copy, login, player):
    response = _post(
        login(player),
        club,
        copy,
        {"notes": "a\r\nb", "conditions": [" Poisoned ", ""]},
        HTTP_ACCEPT="application/json",
    )
    assert response.status_code == 200
    assert response.json() == {"notes_length": 3, "conditions": ["Poisoned"]}


def test_gm_and_admin_can_save(club, copy, login, game_master, club_admin):
    for user in (game_master, club_admin):
        assert _post(login(user), club, copy, {"notes": "x"}).status_code == 303


def test_other_player_deleted_and_get(club, copy, login, other_player, player):
    assert _post(login(other_player), club, copy, {"notes": "x"}).status_code == 404
    assert login(player).get(_url(club, copy)).status_code == 405
    copy.soft_delete()
    assert _post(login(player), club, copy, {"notes": "x"}).status_code == 404


def test_dead_character_is_read_only(club, copy, login, player, character):
    copy.notes, copy.conditions = "Old", ["Prone"]
    copy.save()
    character.died_on = timezone.localdate()
    character.save()
    client = login(player)
    assert _post(client, club, copy, {"notes": "New"}).status_code == 409
    assert (
        _post(client, club, copy, {"notes": "New"}, HTTP_ACCEPT="application/json").status_code
        == 409
    )
    copy.refresh_from_db()
    assert copy.notes == "Old"
    page = client.get(_page(club, copy)).content.decode()
    assert "Old" in page and "Prone" in page and "data-play-notes" not in page


def test_limits(club, copy, login, player):
    client = login(player)
    js = {"HTTP_ACCEPT": "application/json"}
    assert _post(client, club, copy, {"notes": "x" * 5001}, **js).status_code == 400
    assert _post(client, club, copy, {"notes": "\r\n".join(["a"] * 2500)}, **js).status_code == 200
    assert (
        _post(client, club, copy, {"conditions": [f"c{i}" for i in range(11)]}, **js).status_code
        == 400
    )
    assert _post(client, club, copy, {"conditions": ["x" * 61]}, **js).status_code == 400
    assert _post(client, club, copy, {"conditions": ["a\x00b"]}, **js).status_code == 400
    assert _post(client, club, copy, {"notes": "a\x00b"}, **js).status_code == 400
    assert _post(client, club, copy, {"conditions": ["x" * 61]}).status_code == 303


def test_add_remove_blank_and_duplicate(club, copy, login, player):
    client = login(player)
    js = {"HTTP_ACCEPT": "application/json"}
    data = {"conditions": ["A", "", "a", "B"], "new_condition": "C"}
    assert _post(client, club, copy, data, **js).json()["conditions"] == ["A", "B", "C"]
    data = {"conditions": ["A", "B", "C"], "remove": "1"}
    assert _post(client, club, copy, data, **js).json()["conditions"] == ["A", "C"]
    data = {"conditions": ["A", "C"], "remove": "9"}
    assert _post(client, club, copy, data, **js).json()["conditions"] == ["A", "C"]


def test_html_is_escaped(club, copy, login, player, game_master, character):
    client = login(player)
    _post(client, club, copy, {"notes": XSS, "conditions": [XSS]})
    for page_client in (client, login(game_master)):
        page = page_client.get(_page(club, copy)).content.decode()
        assert XSS not in page
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page
    character.died_on = timezone.localdate()
    character.save()
    page = client.get(_page(club, copy)).content.decode()
    assert XSS not in page and "&lt;script&gt;" in page


def test_save_keeps_state(club, copy, login, player):
    other = PlayCopy.objects.get(pk=copy.pk)
    other.state = {**other.state, "hp": 1}
    other.save(update_fields=["state"])
    _post(login(player), club, copy, {"notes": "x"})
    copy.refresh_from_db()
    assert copy.state == other.state


def test_default_submit_button_comes_first(club, copy, login, player):
    """Enter in a text box uses the first submit button, so it must not be a Remove button."""
    copy.conditions = ["Prone"]
    copy.save()
    form = login(player).get(_page(club, copy)).content.decode().split("data-play-notes", 1)[1]
    first = form[form.index("<button") :]
    assert "data-notes-default" in first.split(">", 1)[0]
    assert 'name="remove"' not in first.split("</button>", 1)[0]
