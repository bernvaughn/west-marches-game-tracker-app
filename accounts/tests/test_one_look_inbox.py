import datetime
from types import SimpleNamespace

import pytest
from django.template.loader import render_to_string
from django.urls import reverse

from accounts.models import Membership, Message


@pytest.fixture
def msg(club, player, character):
    return Message.objects.create(
        club=club,
        sender=Membership.objects.get(user=player, club=club),
        character=character,
        body="Please grant",
    )


def _url(name, club, *args):
    return reverse(f"accounts:{name}", args=[club.slug, *args])


def _footer(page):
    return page.split('class="modal-footer"', 1)[-1] if 'class="modal-footer"' in page else page


def _add_payload(character):
    return {
        "character": character.pk,
        "note": "n",
        "date": "2026-01-02",
        "coins_gp": 5,
        "action": "add",
        "items-TOTAL_FORMS": 3,
        "items-INITIAL_FORMS": 0,
        "items-MIN_NUM_FORMS": 0,
        "items-MAX_NUM_FORMS": 3,
    }


@pytest.mark.story("U645")
@pytest.mark.parametrize("hx", [{"HTTP_HX_REQUEST": "true"}, {}])
def test_give_review_is_the_one_primary_and_last(club, club_admin, character, msg, login, hx):
    c = login(club_admin)
    url = _url("message_give_coins", club, msg.pk)
    page = c.get(url, **hx).content.decode()
    assert page.count("btn btn-primary") == 1
    assert 'value="review" class="btn btn-primary order-last"' in page
    assert 'value="add" class="btn btn-outline-secondary"' in page
    r = c.post(url, _add_payload(character), **hx)
    page = r.content.decode()
    assert "Review Batch" in page
    assert 'class="btn btn-outline-secondary order-last"' in page
    assert "btn-primary" not in page.split("Review Batch")[0].rsplit("<form", 1)[-1]


@pytest.mark.story("U642")
def test_empty_character_shows_em_dash(club, club_admin, player, login):
    sender = Membership.objects.get(user=player, club=club)
    m = Message.objects.create(club=club, sender=sender, body="No char")
    Message.objects.create(
        club=club, sender=sender, body="No char", kind=Message.Kind.STOCK_REQUEST
    )
    for name in ("message_new", "stock_request_new"):
        page = login(player).get(_url(name, club)).content.decode()
        assert "—" in page
        assert ">-<" not in page
    page = login(club_admin).get(_url("message_inbox", club)).content.decode()
    assert m.body in page
    assert ">-<" not in page
    assert "—" in page


@pytest.mark.story("U640")
def test_message_dates_use_datetime_format(club, club_admin, msg, login):
    stamp = datetime.datetime(2026, 12, 18, 9, 5, tzinfo=datetime.UTC)
    Message.objects.filter(pk=msg.pk).update(created=stamp)
    c = login(club_admin)
    from django.template.defaultfilters import date
    from django.utils import timezone

    expected = date(timezone.localtime(stamp), "DATETIME_FORMAT")
    assert expected in c.get(_url("message_detail", club, msg.pk)).content.decode()
    preview = c.get(_url("review_inbox_preview", club, "messages", msg.pk)).content.decode()
    assert expected in preview


@pytest.mark.story("U641")
@pytest.mark.parametrize(("status", "tone"), [("approved", "success"), ("declined", "danger")])
def test_decision_pill_uses_shared_badge(status, tone):
    mr = SimpleNamespace(
        name="Sword",
        description="d",
        status=status,
        get_status_display=lambda: status.title(),
        decision_note="",
        slot=SimpleNamespace(get_rarity_display=lambda: "Rare"),
    )
    message = SimpleNamespace(
        kind="magic_item_request",
        body="b",
        magic_request=SimpleNamespace(first=lambda: mr),
    )
    html = render_to_string(
        "accounts/inbox/_message_body.html", {"message": message, "club_features": []}
    )
    assert f"wm-badge--{tone}" in html
    assert 'class="badge' not in html


@pytest.mark.story("U660")
def test_empty_review_inbox_shows_empty_panel(club, club_admin, login):
    page = login(club_admin).get(_url("review_inbox", club)).content.decode()
    assert "wm-empty" in page
    assert "Nothing is waiting for you." in page
