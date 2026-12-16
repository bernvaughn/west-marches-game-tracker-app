import datetime

import pytest
from django.urls import reverse

from accounts.models import Membership, Message
from accounts.views import inbox
from core.models import UsedFormToken
from core.once import DUPLICATE_MESSAGE
from ledger.models import LedgerEntry
from ledger.services import LedgerError, coin_balance

pytestmark = pytest.mark.story("U440")

HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def msg(club, player, character):
    return Message.objects.create(
        club=club,
        sender=Membership.objects.get(user=player, club=club),
        character=character,
        body="Please grant",
    )


def url(club, msg, kind="coins"):
    return reverse(f"accounts:message_give_{kind}", args=[club.slug, msg.pk])


def payload(character, **extra):
    data = {
        "character": character.pk,
        "note": "From message",
        "date": datetime.date(2026, 1, 2).isoformat(),
        "items-TOTAL_FORMS": 3,
        "items-INITIAL_FORMS": 0,
        "items-MIN_NUM_FORMS": 0,
        "items-MAX_NUM_FORMS": 3,
    }
    data.update(extra)
    return data


def confirm(client, club, msg, character, token, **kw):
    data = payload(character, coins_gp=3, confirmed="1", once_token=token)
    return client.post(url(club, msg), data, **kw)


def test_single_page_twice_saves_once(club, club_admin, character, msg, login):
    c = login(club_admin)
    first = confirm(c, club, msg, character, "tok-a")
    assert first.status_code == 302
    second = confirm(c, club, msg, character, "tok-a")
    assert second.status_code == 302
    assert second["Location"].startswith(url(club, msg))
    page = c.get(second["Location"]).content.decode()
    assert DUPLICATE_MESSAGE in page
    assert LedgerEntry.objects.filter(character=character).count() == 1
    assert coin_balance(character) == 3 * 100


def test_single_modal_twice_saves_once(club, club_admin, character, msg, login):
    c = login(club_admin)
    assert confirm(c, club, msg, character, "tok-m", **HX).status_code == 204
    r = confirm(c, club, msg, character, "tok-m", **HX)
    assert r.status_code == 204
    assert "appModalClose" in r["HX-Trigger"]
    assert DUPLICATE_MESSAGE in r["HX-Trigger"] and "info" in r["HX-Trigger"]
    assert LedgerEntry.objects.count() == 1


def _seed_batch(c, club, msg, character):
    for gp in (1, 2):
        r = c.post(url(club, msg), payload(character, coins_gp=gp, action="add"))
        assert r.status_code == 200


def test_batch_twice_saves_once(club, club_admin, character, msg, login):
    c = login(club_admin)
    _seed_batch(c, club, msg, character)
    assert confirm(c, club, msg, character, "tok-b", **HX).status_code == 204
    assert LedgerEntry.objects.count() == 1
    r = confirm(c, club, msg, character, "tok-b", **HX)
    assert DUPLICATE_MESSAGE in r["HX-Trigger"]
    assert LedgerEntry.objects.count() == 1


def test_batch_race_path_refused_in_transaction(
    club, club_admin, character, msg, login, monkeypatch
):
    c = login(club_admin)
    _seed_batch(c, club, msg, character)
    assert confirm(c, club, msg, character, "tok-r", **HX).status_code == 204
    _seed_batch(c, club, msg, character)
    monkeypatch.setattr(inbox, "_token_used", lambda request: False)
    r = confirm(c, club, msg, character, "tok-r", **HX)
    assert DUPLICATE_MESSAGE in r["HX-Trigger"]
    assert LedgerEntry.objects.count() == 1


def test_two_tokens_save_twice(club, club_admin, character, msg, login):
    c = login(club_admin)
    confirm(c, club, msg, character, "t1")
    confirm(c, club, msg, character, "t2")
    assert LedgerEntry.objects.count() == 2


def test_failed_write_leaves_token_free(club, club_admin, character, msg, login, monkeypatch):
    c = login(club_admin)

    def boom(*a, **k):
        raise LedgerError("nope")

    monkeypatch.setattr(inbox, "record", boom)
    r = confirm(c, club, msg, character, "tok-f")
    assert r.status_code == 200 and "nope" in r.content.decode()
    assert not UsedFormToken.objects.exists()
    monkeypatch.undo()
    assert confirm(c, club, msg, character, "tok-f").status_code == 302
    assert LedgerEntry.objects.count() == 1


@pytest.mark.parametrize("extra", [{}, HX])
def test_review_has_fresh_token(club, club_admin, character, msg, login, extra):
    c = login(club_admin)
    data = payload(character, coins_gp=3, once_token="old")
    html = c.post(url(club, msg), data, **extra).content.decode()
    assert html.count('name="once_token"') == 1
    assert 'value="old"' not in html
    assert "data-submit-once" in html


def test_batch_review_has_fresh_token(club, club_admin, character, msg, login):
    c = login(club_admin)
    _seed_batch(c, club, msg, character)
    data = payload(character, coins_gp=1, review="1", once_token="old")
    html = c.post(url(club, msg), data, **HX).content.decode()
    assert html.count('name="once_token"') <= 1
    assert 'value="old"' not in html
