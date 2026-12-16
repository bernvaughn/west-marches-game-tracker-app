import pytest
from django.urls import reverse

from accounts.models import Membership
from core.models import UsedFormToken
from core.once import DUPLICATE_MESSAGE
from downtime import services
from downtime.models import DowntimePointEntry
from player_characters.models import Character

pytestmark = [pytest.mark.story("U440"), pytest.mark.django_db]


@pytest.fixture
def second(club, other_player):
    owner = Membership.objects.get(user=other_player, club=club)
    return Character.objects.create(club=club, owner=owner, name="Borin")


def url(club):
    return reverse("downtime:points_award", args=[club.slug])


def post(client, club, chars, token=None, path=None, **extra):
    data = {
        "characters": [c.pk for c in chars],
        "direction": "give",
        "points": 2,
        "note": "Well played",
        "date": "2026-11-01",
    }
    if token is not None:
        data["once_token"] = token
    data.update(extra)
    return client.post(path or url(club), data)


def notices():
    from player_items.models import PlayerNotice

    return PlayerNotice.objects.count()


def test_same_token_twice_saves_once(club, login, game_master, character, second):
    c = login(game_master)
    first = post(c, club, [character, second], token="t1")
    before = notices()
    again = post(c, club, [character, second], token="t1")
    assert first.status_code == 302
    assert again.status_code == 302
    assert again.url == url(club)
    assert DowntimePointEntry.objects.count() == 2
    assert services.balance(character) == 2 == services.balance(second)
    assert notices() == before
    page = c.get(again.url)
    assert DUPLICATE_MESSAGE in page.content.decode()


def test_different_tokens_both_save(club, login, game_master, character):
    c = login(game_master)
    post(c, club, [character], token="t1")
    post(c, club, [character], token="t2")
    assert services.balance(character) == 4


def test_failed_write_leaves_token_free(club, login, game_master, character):
    c = login(game_master)
    resp = post(c, club, [character], token="t1", direction="take")
    assert resp.status_code == 200
    assert not UsedFormToken.objects.exists()
    assert post(c, club, [character], token="t1").status_code == 302
    assert services.balance(character) == 2


def test_no_token_still_saves_twice(club, login, game_master, character):
    c = login(game_master)
    post(c, club, [character])
    post(c, club, [character])
    assert services.balance(character) == 4


def test_form_carries_token_and_script_hook(club, login, game_master):
    html = login(game_master).get(url(club)).content.decode()
    assert 'name="once_token"' in html
    assert "data-submit-once" in html


def test_duplicate_keeps_query_string(club, login, game_master, character):
    c = login(game_master)
    path = f"{url(club)}?character={character.pk}"
    post(c, club, [character], token="t1", path=path)
    again = post(c, club, [character], token="t1", path=path)
    assert again.url == path
    assert services.balance(character) == 2
