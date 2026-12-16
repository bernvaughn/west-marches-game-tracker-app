import pytest

from core.models import UsedFormToken
from ledger.models import LedgerEntry
from ledger.services import Line, coin_balance, record
from player_characters.tests.characters.conftest import _character
from player_characters.tests.characters.test_adjust import payload, url
from player_characters.tests.characters.test_bulk_award import bulk_award_url, bulk_payload

pytestmark = [pytest.mark.django_db, pytest.mark.story("U440")]


@pytest.fixture
def second_character(club, player):
    return _character(club, player, "Brannoc")


@pytest.fixture
def funded(character, item):
    record(character, "award", [Line(coins=1000), Line(item=item, quantity=5)])
    return character


DUPLICATE = "This was already saved. It was not saved again."


def count(character):
    return LedgerEntry.objects.filter(character=character).count()


def follow(client, response):
    return client.get(response["Location"])


def test_bulk_award_same_token_pays_once(login, game_master, club, character, second_character):
    c = login(game_master)
    data = bulk_payload(
        [character, second_character], {}, coins={character: 500, second_character: 300}
    )
    data["once_token"] = "tok-bulk"
    assert c.post(bulk_award_url(club), data).status_code == 302
    r = c.post(bulk_award_url(club), data)
    assert r.status_code == 302
    assert r["Location"] == bulk_award_url(club)
    assert DUPLICATE in follow(c, r).content.decode()
    assert coin_balance(character) == 500
    assert coin_balance(second_character) == 300
    assert count(character) == 1


def test_bulk_award_two_tokens_pay_twice(login, game_master, club, character):
    c = login(game_master)
    for tok in ("a", "b"):
        data = bulk_payload([character], {}, coins={character: 500})
        data["once_token"] = tok
        c.post(bulk_award_url(club), data)
    assert coin_balance(character) == 1000


def test_adjust_same_token_once(login, game_master, club, character):
    c = login(game_master)
    data = payload(cp=300, direction="give", once_token="tok-adj")
    assert c.post(url(club, character, "adjust"), data).status_code == 302
    r = c.post(url(club, character, "adjust"), data)
    assert r.status_code == 302
    assert r["Location"] == url(club, character, "adjust")
    assert DUPLICATE in follow(c, r).content.decode()
    assert count(character) == 1
    assert coin_balance(character) == 300


def test_adjust_two_tokens_save_twice(login, game_master, club, character):
    c = login(game_master)
    for tok in ("a", "b"):
        c.post(url(club, character, "adjust"), payload(cp=300, direction="give", once_token=tok))
    assert count(character) == 2


def test_consume_same_token_once(login, game_master, club, funded, item):
    c = login(game_master)
    before = count(funded)
    data = payload(item, 1, cp=100, note="", once_token="tok-con")
    assert c.post(url(club, funded, "consume"), data).status_code == 302
    r = c.post(url(club, funded, "consume"), data)
    assert r.status_code == 302
    assert r["Location"] == url(club, funded, "consume")
    assert DUPLICATE in follow(c, r).content.decode()
    assert count(funded) == before + 1


def test_failed_write_frees_token(login, game_master, club, character):
    c = login(game_master)
    take = payload(cp=500, direction="take", once_token="tok-fail")
    r = c.post(url(club, character, "adjust"), take)
    assert r.status_code == 200
    assert count(character) == 0
    assert not UsedFormToken.objects.filter(token="tok-fail").exists()
    c.post(url(club, character, "adjust"), payload(cp=900, direction="give", once_token="x"))
    assert c.post(url(club, character, "adjust"), take).status_code == 302
    assert coin_balance(character) == 400


@pytest.mark.parametrize("page", ["adjust", "consume"])
def test_get_renders_token(login, game_master, club, character, page):
    html = login(game_master).get(url(club, character, page)).content.decode()
    assert 'name="once_token"' in html
    assert "data-submit-once" in html


def test_bulk_get_renders_token(login, game_master, club, character):
    html = login(game_master).get(bulk_award_url(club)).content.decode()
    assert 'name="once_token"' in html
    assert "data-submit-once" in html
