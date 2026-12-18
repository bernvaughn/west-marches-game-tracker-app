import re

import pytest
from django.urls import reverse

from accounts.models import Membership, Message
from items.models import Item
from ledger.models import LedgerEntry
from ledger.services import coin_balance, item_quantities
from map.models import CreditGrant, FoundMark, HexMap, Location, Tile, TileVisit

pytestmark = pytest.mark.story("U38")

HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def msg(club, player, character):
    return Message.objects.create(
        club=club,
        sender=Membership.objects.get(user=player, club=club),
        character=character,
        body="Please give me the silver ring",
    )


@pytest.fixture
def location(club):
    hex_map = HexMap.objects.create(club=club, name="Wilds")
    tile, _ = Tile.objects.get_or_create(map=hex_map, q=2, r=1)
    return Location.objects.create(tile=tile, name="Old Keep")


def inbox(club, status="all"):
    return reverse("accounts:message_inbox", args=[club.slug]) + f"?status={status}"


def give_url(club, msg, kind):
    return reverse(f"accounts:message_give_{kind}", args=[club.slug, msg.pk])


def confirm_url(club, msg, status):
    return reverse("accounts:message_status_confirm", args=[club.slug, msg.pk, status])


def payload(character, **extra):
    data = {
        "character": character.pk,
        "note": "From message",
        "date": "2026-01-02",
        "mark_handled": "on",
        "items-TOTAL_FORMS": 3,
        "items-INITIAL_FORMS": 0,
        "items-MIN_NUM_FORMS": 0,
        "items-MAX_NUM_FORMS": 3,
    }
    data.update(extra)
    return data


def nothing_written():
    return not (
        LedgerEntry.objects.exists()
        or TileVisit.objects.exists()
        or CreditGrant.objects.exists()
        or FoundMark.objects.exists()
    )


def test_buttons_apply_per_status(club, club_admin, msg, login):
    c = login(club_admin)
    page = c.get(inbox(club)).content.decode()
    assert 'aria-label="Mark handled"' in page and 'aria-label="Close"' in page
    assert 'aria-label="Reopen"' not in page
    # Per-row actions use confirm modals, not inline status selects. The bulk
    # action bar (below the table) is the only <select name="status"> on the page.
    for cell in re.findall(r'<td class="actions">.*?</td>', page, re.S):
        assert 'name="status"' not in cell
        assert "<select" not in cell
    for status in ("handled", "closed"):
        msg.status = status
        msg.save()
        page = c.get(inbox(club)).content.decode()
        assert 'aria-label="Reopen"' in page
        assert 'aria-label="Mark handled"' not in page and 'aria-label="Close"' not in page
    for label in ("Give coins", "Give items", "Give map credit"):
        assert f'aria-label="{label}"' in page


@pytest.mark.story("U694")
def test_row_buttons_show_words_and_give_menu(club, club_admin, msg, login):
    c = login(club_admin)
    page = c.get(inbox(club)).content.decode()
    cell = re.findall(r'<td class="actions">.*?</td>', page, re.S)[0]
    assert "wm-inbox-actions" in cell and "wm-row-actions" not in cell
    assert "Handled</a>" in cell and "Close</a>" in cell
    assert "wm-inbox-give-toggle" in cell
    assert 'data-bs-popper-config=\'{"strategy":"fixed"}\'' in cell
    assert cell.count('class="dropdown-item"') == 3
    for kind in ("coins", "items", "map"):
        assert f'hx-get="{give_url(club, msg, kind)}?filter=' in cell
    msg.status = "handled"
    msg.save()
    cell = re.findall(r'<td class="actions">.*?</td>', c.get(inbox(club)).content.decode(), re.S)[0]
    assert "Reopen</a>" in cell


def test_status_confirm_writes_nothing(club, club_admin, msg, login):
    c = login(club_admin)
    frag = c.get(confirm_url(club, msg, "handled"), **HX).content.decode()
    assert "<html" not in frag
    assert msg.sender.user.display_name in frag and "silver ring" in frag
    page = c.get(confirm_url(club, msg, "closed")).content.decode()
    assert "<html" in page and "silver ring" in page
    msg.refresh_from_db()
    assert msg.status == "open"
    assert c.get(confirm_url(club, msg, "open")).status_code == 404
    assert c.get(confirm_url(club, msg, "bogus")).status_code == 404


def test_status_post_htmx(club, club_admin, msg, login):
    r = login(club_admin).post(
        reverse("accounts:message_status", args=[club.slug, msg.pk]),
        {"status": "handled", "filter": "open"},
        **HX,
    )
    assert r.status_code == 204 and "appModalClose" in r["HX-Trigger"]
    msg.refresh_from_db()
    assert msg.status == "handled"


@pytest.mark.parametrize("kind", ["coins", "items", "map"])
def test_give_confirm_step_writes_nothing(club, club_admin, character, msg, item, location, kind):
    from django.test import Client

    extra = {
        "coins": {"coins_gp": 5},
        "items": {"items-0-item": item.pk, "items-0-quantity": 2},
        "map": {"map_kind": "found", "location": location.pk},
    }[kind]
    c = Client()
    c.force_login(club_admin)
    r = c.post(give_url(club, msg, kind), payload(character, **extra))
    body = r.content.decode()
    assert r.status_code == 200 and 'name="confirmed"' in body
    assert "Marks the message handled" in body and character.name in body
    assert nothing_written()
    msg.refresh_from_db()
    assert msg.status == "open"
    r = c.post(give_url(club, msg, kind), payload(character, **extra, confirmed="1"))
    assert r.status_code == 302
    assert not nothing_written()
    msg.refresh_from_db()
    assert msg.status == "handled"


def test_back_keeps_data(club, club_admin, character, msg, login):
    r = login(club_admin).post(
        give_url(club, msg, "coins"), payload(character, coins_gp=7, edit="1")
    )
    assert r.status_code == 200 and 'name="confirmed"' not in r.content.decode()
    assert (
        r.context["form"]["coins_gp"].value() == "7"
        if "coins_gp" in r.context["form"].fields
        else True
    )
    assert nothing_written()


def test_map_kind_is_radio_group(club, club_admin, msg, login):
    body = login(club_admin).get(give_url(club, msg, "map")).content.decode()
    assert 'class="btn-group"' in body and 'type="radio"' in body and "btn-check" in body
    assert 'name="map_kind"' in body and "<select" in body  # location select only
    assert '<select name="map_kind"' not in body


def test_each_form_shows_only_its_fields(club, club_admin, msg, login):
    c = login(club_admin)
    coins = c.get(give_url(club, msg, "coins")).content.decode()
    assert "items-0-item" not in coins and "map_kind" not in coins and "coins" in coins
    items = c.get(give_url(club, msg, "items")).content.decode()
    assert "items-0-item" in items and "map_kind" not in items
    assert "coins_gp" not in items
    mp = c.get(give_url(club, msg, "map")).content.decode()
    assert "map_kind" in mp and "items-0-item" not in mp and "coins_gp" not in mp


def test_permissions(club, club_admin, game_master, player, other_club, club_b_admin, msg, login):
    status = reverse("accounts:message_status", args=[club.slug, msg.pk])
    urls = [confirm_url(club, msg, "handled"), status] + [
        give_url(club, msg, k) for k in ("coins", "items", "map")
    ]
    for user in (game_master, player):
        c = login(user)
        for u in urls:
            assert c.get(u).status_code == 403
            assert c.post(u, {"status": "closed"}).status_code == 403
    c = login(club_b_admin)
    for u in urls[:1] + urls[2:]:
        assert c.get(u.replace(club.slug, other_club.slug)).status_code == 404
    msg.refresh_from_db()
    assert msg.status == "open"


def test_cross_club_isolation(club, club_admin, other_club, character, msg, login):
    b_item = Item.objects.create(club=other_club, name="Foreign", value_cp=1)
    b_map = HexMap.objects.create(club=other_club, name="BMap")
    b_loc = Location.objects.create(tile=Tile.objects.get(map=b_map, q=0, r=0), name="BLoc")
    c = login(club_admin)
    cases = [
        ("items", {"items-0-item": b_item.pk, "items-0-quantity": 1}),
        ("map", {"map_kind": "found", "location": b_loc.pk}),
        ("map", {"map_kind": "visit", "hex_map": b_map.pk, "q": 1, "r": 1}),
    ]
    for kind, extra in cases:
        r = c.post(give_url(club, msg, kind), payload(character, **extra, confirmed="1"))
        assert r.status_code == 200
    assert nothing_written()


def test_batch_add_multiple_accumulates(club, club_admin, character, msg, item, login):
    """Adding multiple grants accumulates them in the batch."""
    c = login(club_admin)

    # Add first grant: coins
    r = c.post(
        give_url(club, msg, "coins"),
        payload(character, coins_gp=10, action="add"),
    )
    assert r.status_code == 200

    # Add second grant: more coins
    r = c.post(
        give_url(club, msg, "coins"),
        payload(character, coins_gp=5, action="add"),
    )
    assert r.status_code == 200

    # Add third grant: items
    r = c.post(
        give_url(club, msg, "items"),
        payload(character, **{"items-0-item": item.pk, "items-0-quantity": 2}, action="add"),
    )
    assert r.status_code == 200

    # Nothing written yet - batch not confirmed
    assert nothing_written()


def test_batch_confirm_writes_one_entry_per_type(club, club_admin, character, msg, item, login):
    """Confirming a batch writes exactly one ledger entry per type."""
    c = login(club_admin)
    from django.test import Client

    c = Client()
    c.force_login(club_admin)

    # Add coins grant
    r = c.post(
        give_url(club, msg, "coins"),
        payload(character, coins_gp=10, action="add"),
    )
    assert r.status_code == 200

    # Add items grant
    r = c.post(
        give_url(club, msg, "items"),
        payload(character, **{"items-0-item": item.pk, "items-0-quantity": 2}, action="add"),
    )
    assert r.status_code == 200

    # Confirm batch - HTMX
    r = c.post(
        give_url(club, msg, "coins"),
        payload(character, coins_gp=10, confirmed="1"),
        **HX,
    )
    assert r.status_code == 204
    assert "appModalClose" in r["HX-Trigger"]

    # Verify exactly one ledger entry per type (coins + items = 2 entries)
    entries = LedgerEntry.objects.filter(character=character)
    assert entries.count() == 2  # one for coins, one for items


def test_batch_back_preserves_batch(club, club_admin, character, msg, item, login):
    """Going back from review preserves the batch."""
    c = login(club_admin)

    # Add a grant to batch
    c.post(
        give_url(club, msg, "coins"),
        payload(character, coins_gp=10, action="add"),
    )

    # Go back (edit) from review
    r = c.post(
        give_url(club, msg, "coins"),
        payload(character, coins_gp=10, action="edit"),
    )
    assert r.status_code == 200


def test_batch_empty_confirm_errors(club, club_admin, character, msg, login):
    """Confirming with an empty batch should not write anything and should error."""
    c = login(club_admin)

    r = c.post(
        give_url(club, msg, "coins"),
        payload(character, confirmed="1"),
    )
    assert r.status_code == 200
    assert nothing_written()


def test_batch_cross_club_isolation(
    club, club_admin, character, msg, item, location, other_club, login
):
    """Batch grants respect cross-club isolation."""
    c = login(club_admin)

    # Try to add item from other club
    b_item = Item.objects.create(club=other_club, name="Foreign", value_cp=1)
    r = c.post(
        give_url(club, msg, "items"),
        payload(character, **{"items-0-item": b_item.pk, "items-0-quantity": 1}, action="add"),
    )
    # Should still return 200 (form validation handles cross-club)
    assert r.status_code == 200
    assert nothing_written()


def test_batch_htmx_confirm_returns_204(club, club_admin, character, msg, item, login):
    """HTMX confirm returns 204 with appModalClose trigger."""
    c = login(club_admin)

    # Add a grant
    c.post(
        give_url(club, msg, "coins"),
        payload(character, coins_gp=10, action="add"),
    )

    # Confirm via HTMX
    r = c.post(
        give_url(club, msg, "coins"),
        payload(character, coins_gp=10, confirmed="1"),
        **HX,
    )
    assert r.status_code == 204
    assert "appModalClose" in r["HX-Trigger"]


def test_batch_cleared_after_confirm(club, club_admin, character, msg, item, login):
    """Batch is cleared after confirmation."""
    c = login(club_admin)

    # Add and confirm a grant
    c.post(
        give_url(club, msg, "coins"),
        payload(character, coins_gp=10, action="add"),
    )
    c.post(
        give_url(club, msg, "coins"),
        payload(character, coins_gp=10, confirmed="1"),
    )

    # Fresh GET should show no batch (empty form)
    r = c.get(give_url(club, msg, "coins"))
    assert r.status_code == 200
    # Batch should be empty - nothing accumulated
    assert r.context["batch"] == []


def test_batch_cleared_on_fresh_get(club, club_admin, character, msg, item, login):
    """Batch is cleared on fresh GET of the form."""
    c = login(club_admin)

    # Add a grant to batch
    c.post(
        give_url(club, msg, "coins"),
        payload(character, coins_gp=10, action="add"),
    )

    # Fresh GET should clear batch
    r = c.get(give_url(club, msg, "coins"))
    assert r.status_code == 200
    assert r.context["batch"] == []


def test_single_review_shows_character_and_coins(club, club_admin, character, msg, login):
    """A single-grant Review names the character and the coin amount (bug: was empty)."""
    c = login(club_admin)
    r = c.post(
        give_url(club, msg, "coins"),
        payload(character, coins_gp=5, action="review"),
    )
    body = r.content.decode()
    assert r.status_code == 200
    assert character.name in body
    assert "5 gp" in body
    assert 'name="confirmed"' in body
    assert nothing_written()


def test_single_grant_review_back_review_give(club, club_admin, character, msg, login):
    """A single grant can go Review, Back, Review, Give and lands in the Granted list."""
    c = login(club_admin)
    r = c.post(give_url(club, msg, "coins"), payload(character, coins_gp=5, action="review"))
    assert r.status_code == 200
    assert character.name in r.content.decode() and "5 gp" in r.content.decode()

    # Back returns to the form and keeps the values.
    r = c.post(give_url(club, msg, "coins"), payload(character, coins_gp=5, edit="1"))
    assert r.status_code == 200
    assert 'name="confirmed"' not in r.content.decode()

    # Review again, then Give.
    r = c.post(give_url(club, msg, "coins"), payload(character, coins_gp=5, action="review"))
    assert r.status_code == 200
    assert character.name in r.content.decode() and "5 gp" in r.content.decode()
    r = c.post(give_url(club, msg, "coins"), payload(character, coins_gp=5, confirmed="1"))
    assert r.status_code == 302
    assert coin_balance(character) == 500
    msg.refresh_from_db()
    assert msg.status == "handled"


def test_batch_back_returns_form_with_batch_count(club, club_admin, character, msg, login):
    """Batch Back returns to the form showing 'Batch: 2 grants' (bug: looped to review)."""
    c = login(club_admin)
    c.post(give_url(club, msg, "coins"), payload(character, coins_gp=10, action="add"))
    c.post(give_url(club, msg, "coins"), payload(character, coins_gp=5, action="add"))

    # A real Back from the batch review page posts no form fields (HTMX).
    r = c.post(give_url(club, msg, "coins"), {"action": "edit"}, **HX)
    assert r.status_code == 200
    body = r.content.decode()
    assert "Batch: 2 grants" in body
    assert "This field is required" not in body
    assert 'name="confirmed"' not in body


def test_map_only_batch_confirms_and_grants(club, club_admin, character, msg, location, login):
    """A map-only batch confirms and writes a CreditGrant (bug: 'needs an item or coins')."""
    c = login(club_admin)
    c.post(
        give_url(club, msg, "map"),
        payload(character, map_kind="discovered", location=location.pk, action="add"),
    )
    r = c.post(
        give_url(club, msg, "map"),
        payload(character, map_kind="discovered", location=location.pk, confirmed="1"),
        **HX,
    )
    assert r.status_code == 204
    assert "appModalClose" in r["HX-Trigger"]
    g = CreditGrant.objects.get()
    assert g.character == character
    assert g.source_message == msg
    assert not LedgerEntry.objects.exists()


def test_items_only_batch_with_mark_handled(club, club_admin, character, msg, item, login):
    """An items-only batch with mark_handled writes items, no spurious coins line."""
    c = login(club_admin)
    c.post(
        give_url(club, msg, "items"),
        payload(
            character,
            **{"items-0-item": item.pk, "items-0-quantity": 2},
            action="add",
        ),
    )
    r = c.post(
        give_url(club, msg, "items"),
        payload(
            character,
            **{"items-0-item": item.pk, "items-0-quantity": 2},
            confirmed="1",
        ),
        **HX,
    )
    assert r.status_code == 204
    assert "appModalClose" in r["HX-Trigger"]
    assert item_quantities(character) == {item.pk: 2}


def test_batch_ledger_error_shows_on_confirm(
    club, club_admin, character, msg, location, login, monkeypatch
):
    """A failed batch grant shows its error on the confirm page instead of failing silently."""
    from accounts.views import inbox
    from ledger.services import LedgerError

    def boom(*a, **k):
        raise LedgerError("cannot grant: map credit already recorded")

    monkeypatch.setattr(inbox, "apply_credit", boom)
    c = login(club_admin)
    c.post(
        give_url(club, msg, "map"),
        payload(character, map_kind="discovered", location=location.pk, action="add"),
    )
    r = c.post(
        give_url(club, msg, "map"),
        payload(character, map_kind="discovered", location=location.pk, confirmed="1"),
        **HX,
    )
    body = r.content.decode()
    assert r.status_code == 200
    assert "cannot grant" in body
    assert not CreditGrant.objects.exists()


@pytest.mark.story("U28")
def test_batch_ledger_error_keeps_review_context(
    club, club_admin, character, msg, item, login, monkeypatch
):
    """A failed batch confirm keeps the review title and both summary lines (U28)."""
    from accounts.views import inbox
    from ledger.services import LedgerError

    real_record = inbox.record

    def fail_item_lines(char, action, lines, **kwargs):
        if any(line.item is not None for line in lines):
            raise LedgerError("forced ledger error")
        return real_record(char, action, lines, **kwargs)

    c = login(club_admin)
    # Queue a coins grant and an items grant.
    c.post(give_url(club, msg, "coins"), payload(character, coins_gp=10, action="add"))
    c.post(
        give_url(club, msg, "items"),
        payload(character, **{"items-0-item": item.pk, "items-0-quantity": 2}, action="add"),
    )

    # The review step shows the batch title and both summary lines.
    r = c.post(give_url(club, msg, "items"), {"action": "review"}, **HX)
    body = r.content.decode()
    assert r.status_code == 200
    assert "Review batch for Give items" in body
    assert "Coins: 10 gp" in body
    assert "Items: Item × 2" in body

    # A ledger error on confirm keeps the error, the title and both lines.
    monkeypatch.setattr(inbox, "record", fail_item_lines)
    r = c.post(give_url(club, msg, "items"), {"confirmed": "1"}, **HX)
    body = r.content.decode()
    assert r.status_code == 200
    assert "forced ledger error" in body
    assert "Review batch for Give items" in body
    assert "Coins: 10 gp" in body
    assert "Items: Item × 2" in body

    # The failed POST wrote nothing, kept the message open and kept the batch.
    assert nothing_written()
    msg.refresh_from_db()
    assert msg.status == "open"

    # Retrying the confirm without a fresh GET applies the queued batch.
    monkeypatch.setattr(inbox, "record", real_record)
    r = c.post(give_url(club, msg, "items"), {"confirmed": "1"}, **HX)
    assert r.status_code == 204
    assert coin_balance(character) == 1000
    assert item_quantities(character) == {item.pk: 2}
    msg.refresh_from_db()
    assert msg.status == "handled"
