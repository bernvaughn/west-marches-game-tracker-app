"""Tests for the open-container view (slice B)."""

import pytest
from django.test import Client
from django.urls import reverse

from items.models import ContainerOpening, Item
from items.opening import open_container
from items.tests.factories import add_slot, make_container
from ledger.models import LedgerEntry
from ledger.services import Line, item_quantities, recent_changes, record

pytestmark = pytest.mark.django_db


def open_url(club, character, item):
    return reverse(
        "characters:open_container",
        kwargs={"club_slug": club.slug, "pk": character.pk, "item_pk": item.pk},
    )


def detail_url(club, character):
    return reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": character.pk})


def award(character, item, quantity=1, actor=None):
    return record(character, "award", [Line(item=item, quantity=quantity)], actor=actor)


def fixed_container(club, name="Pack", item_name="Rope"):
    container = make_container(club, name=name)
    item = Item.objects.create(club=club, name=item_name, value_cp=1)
    add_slot(container, [(item, 1, 1, 1)], chance_pct=100)
    return container, item


def assert_no_raw_template_syntax(content):
    """Catch template tags or comments that Django printed as text."""
    for token in ("{%", "%}", "{#", "#}", "{{", "}}"):
        assert token not in content, f"raw template syntax {token!r} in response"


# ---------------------------------------------------------------------------
# permissions
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("who", ["player", "game_master", "club_admin"])
def test_owner_gm_and_club_admin_can_open(request, login, club, character, who):
    user = request.getfixturevalue(who)
    container, _ = fixed_container(club)
    award(character, container, actor=user)
    r = login(user).post(open_url(club, character, container))
    assert r.status_code == 200
    assert LedgerEntry.objects.filter(kind="opened").count() == 1
    assert ContainerOpening.objects.count() == 1


def test_other_player_forbidden(login, player, club, character, club_admin, other_player):
    container, _ = fixed_container(club)
    award(character, container, actor=club_admin)
    r = login(other_player).post(open_url(club, character, container))
    assert r.status_code == 403
    assert LedgerEntry.objects.filter(kind="opened").count() == 0


def test_other_club_member_gets_404(login, club, character, foreign_member, club_admin):
    container, _ = fixed_container(club)
    award(character, container, actor=club_admin)
    r = login(foreign_member).post(open_url(club, character, container))
    assert r.status_code == 404


def test_anonymous_redirects_to_login(club, character, club_admin):
    container, _ = fixed_container(club)
    award(character, container, actor=club_admin)
    r = Client().post(open_url(club, character, container))
    assert r.status_code == 302
    assert r.url.startswith("/accounts/login/")


def test_get_returns_405(login, player, club, character, club_admin):
    container, _ = fixed_container(club)
    award(character, container, actor=club_admin)
    r = login(player).get(open_url(club, character, container))
    assert r.status_code == 405


def test_non_container_item_returns_404(login, player, club, character, item):
    r = login(player).post(open_url(club, character, item))
    assert r.status_code == 404


def test_character_in_other_club_returns_404(
    login, player, club, foreign_character, club_admin, other_club
):
    container, _ = fixed_container(other_club)
    award(foreign_character, container, actor=club_admin)
    r = login(player).post(open_url(club, foreign_character, container))
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# result display
# ---------------------------------------------------------------------------


def test_owner_htmx_open_shows_result(login, player, club, character, club_admin):
    container, rope = fixed_container(club)
    award(character, container, actor=club_admin)
    r = login(player).post(open_url(club, character, container), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    content = r.content.decode()
    assert "data-wm-reveal" in content
    assert "data-wm-reveal-item" in content
    assert rope.name in content
    assert "wm-reward-card" in content
    assert_no_raw_template_syntax(content)
    assert LedgerEntry.objects.filter(kind="opened").count() == 1
    assert ContainerOpening.objects.count() == 1


def test_success_open_sends_container_opened_trigger(login, player, club, character, club_admin):
    """A successful open tells the client to refresh the sheet on modal close."""
    container, _ = fixed_container(club)
    award(character, container, actor=club_admin)
    r = login(player).post(open_url(club, character, container), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    assert r["HX-Trigger"] == "containerOpened"


def test_owner_plain_open_shows_result(login, player, club, character, club_admin):
    container, rope = fixed_container(club)
    award(character, container, actor=club_admin)
    r = login(player).post(open_url(club, character, container))
    assert r.status_code == 200
    content = r.content.decode()
    assert "data-wm-reveal" in content
    assert "data-wm-reveal-item" in content
    assert rope.name in content
    assert_no_raw_template_syntax(content)
    assert content.count('class="wm-card"') == 1
    assert LedgerEntry.objects.filter(kind="opened").count() == 1
    assert ContainerOpening.objects.count() == 1


def test_double_post_fails_without_change(login, player, club, character, club_admin):
    container, _ = fixed_container(club)
    award(character, container, actor=club_admin)
    c = login(player)
    r = c.post(open_url(club, character, container))
    assert r.status_code == 200
    assert LedgerEntry.objects.filter(kind="opened").count() == 1
    assert ContainerOpening.objects.count() == 1
    assert container.pk not in item_quantities(character)

    r = c.post(open_url(club, character, container))
    assert r.status_code == 302  # OpenError -> redirect to sheet
    assert LedgerEntry.objects.filter(kind="opened").count() == 1
    assert ContainerOpening.objects.count() == 1
    assert container.pk not in item_quantities(character)


def test_double_post_htmx_shows_error_without_change(login, player, club, character, club_admin):
    container, _ = fixed_container(club)
    award(character, container, actor=club_admin)
    c = login(player)
    r = c.post(open_url(club, character, container), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    r = c.post(open_url(club, character, container), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    assert "has no" in r.content.decode() and container.name in r.content.decode()
    assert_no_raw_template_syntax(r.content.decode())
    # The modal shows the error; no flash message is queued for the next page.
    assert "available to open" not in c.get(detail_url(club, character)).content.decode()
    assert LedgerEntry.objects.filter(kind="opened").count() == 1
    assert ContainerOpening.objects.count() == 1


def test_gm_and_club_admin_see_result_for_players_container(
    login, club, character, game_master, club_admin, player
):
    for who in [game_master, club_admin]:
        container, _ = fixed_container(club)
        award(character, container, actor=club_admin)
        r = login(who).post(open_url(club, character, container), HTTP_HX_REQUEST="true")
        assert r.status_code == 200, who
        assert "data-wm-reveal-item" in r.content.decode()


def test_masked_item_name_appears_after_opening_only(login, player, club, character, club_admin):
    letter = Item.objects.create(club=club, name="Sealed letter", value_cp=1)
    container = make_container(club, name="Mystery Box")
    add_slot(container, [(letter, 1, 1, 1)], chance_pct=100, unknown=True)
    award(character, container, actor=club_admin)

    # Pre-open: the sheet/inventory never shows slot contents.
    r = login(player).get(detail_url(club, character))
    assert r.status_code == 200
    assert "Sealed letter" not in r.content.decode()

    # After opening: the result shows the real rolled item.
    r = login(player).post(open_url(club, character, container), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    assert "Sealed letter" in r.content.decode()
    assert "data-wm-reveal-item" in r.content.decode()


# ---------------------------------------------------------------------------
# inventory button and shop pages
# ---------------------------------------------------------------------------


def test_sheet_open_button_for_owner_only(login, player, club, character, other_player, club_admin):
    container, _ = fixed_container(club)
    rope = Item.objects.create(club=club, name="Rope", value_cp=1)
    award(character, container, actor=club_admin)
    award(character, rope, actor=club_admin)

    r = login(player).get(detail_url(club, character))
    assert r.status_code == 200
    content = r.content.decode()
    assert open_url(club, character, container) in content
    assert f'aria-label="Open {container.name}"' in content
    assert open_url(club, character, rope) not in content

    r = login(other_player).get(detail_url(club, character))
    assert r.status_code == 200
    assert open_url(club, character, container) not in r.content.decode()


def test_shop_pages_show_no_open_button(login, player, club, character, club_admin):
    container, _ = fixed_container(club)
    award(character, container, actor=club_admin)

    r = login(player).get(
        reverse("shops:player_shop", kwargs={"club_slug": club.slug, "character_id": character.pk})
    )
    assert r.status_code == 200
    assert "open_container" not in r.content.decode()
    assert (
        reverse(
            "characters:open_container",
            kwargs={
                "club_slug": club.slug,
                "pk": character.pk,
                "item_pk": container.pk,
            },
        )
        not in r.content.decode()
    )


# ---------------------------------------------------------------------------
# history and recent changes
# ---------------------------------------------------------------------------


def test_history_shows_opened_entry(login, player, club, character, club_admin):
    container, rope = fixed_container(club)
    award(character, container, actor=club_admin)
    open_container(character, container, club_admin)

    r = login(player).get(
        reverse(
            "ledger:character_history",
            kwargs={
                "club_slug": club.slug,
                "pk": character.pk,
            },
        )
    )
    assert r.status_code == 200
    content = r.content.decode()
    assert "Opened" in content
    assert container.name in content
    assert f"+1 {rope.name}" in content


def test_history_shows_opened_entry_with_zero_coins_has_no_coin_block(
    login, player, club, character, club_admin
):
    """An old opening with coins_cp=0 and a slot result renders the slot on
    history with no coin block."""
    container = make_container(club, name="Old Bag")
    rope = Item.objects.create(club=club, name="Rope", value_cp=1)
    add_slot(container, [(rope, 1, 1, 1)], chance_pct=100)
    award(character, container, actor=club_admin)

    entry = record(
        character,
        "opened",
        [Line(item=container, quantity=-1), Line(item=rope, quantity=1)],
        note="Opened Old Bag",
        actor=club_admin,
    )
    ContainerOpening.objects.create(
        entry=entry,
        container=container,
        character=character,
        result=[
            {"slot_id": 1, "position": 0, "hit": True, "option_id": 1, "item_id": rope.pk, "qty": 1}
        ],
        coins_cp=0,
    )

    r = login(player).get(
        reverse(
            "ledger:character_history",
            kwargs={
                "club_slug": club.slug,
                "pk": character.pk,
            },
        )
    )
    assert r.status_code == 200
    content = r.content.decode()
    assert rope.name in content
    assert f"+1 {rope.name}" in content
    # No coin block for an opening that paid out no coins.
    assert "data-wm-coins" not in content


def test_recent_changes_includes_opened(club, character, club_admin):
    container, rope = fixed_container(club)
    award(character, container, actor=club_admin)
    open_container(character, container, club_admin)

    kinds = [e.kind for e in recent_changes(character)]
    assert "opened" in kinds


# ---------------------------------------------------------------------------
# Coin bag tests via view (S1)
# ---------------------------------------------------------------------------


def test_coin_bag_with_no_slots_opens_via_view(login, player, club, character, club_admin):
    """A coin bag with no slots but a coin range opens via the view."""
    bag = make_container(
        club, name="Coin Bag", is_container=True, coins_min_cp=100, coins_max_cp=500
    )
    award(character, bag, actor=club_admin)

    r = login(player).post(open_url(club, character, bag), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    content = r.content.decode()
    assert "data-wm-coins" in content
    assert "data-wm-coins-cp" in content
    assert LedgerEntry.objects.filter(kind="opened").count() == 1


def test_container_without_slots_or_range_refused_via_view(
    login, player, club, character, club_admin
):
    """A container with neither slots nor coin range is refused via the view."""
    container = make_container(club, name="Empty Box")
    award(character, container, actor=club_admin)
    before = LedgerEntry.objects.filter(kind="opened").count()

    r = login(player).post(open_url(club, character, container), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    content = r.content.decode()
    assert "has no slots or coin range" in content
    assert LedgerEntry.objects.filter(kind="opened").count() == before


def test_coin_bag_double_open_fails_via_view(login, player, club, character, club_admin):
    """Opening the same coin bag copy twice fails via the view."""
    bag = make_container(
        club, name="Coin Bag", is_container=True, coins_min_cp=100, coins_max_cp=500
    )
    award(character, bag, actor=club_admin)

    c = login(player)
    r = c.post(open_url(club, character, bag), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    assert LedgerEntry.objects.filter(kind="opened").count() == 1

    r = c.post(open_url(club, character, bag), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    content = r.content.decode()
    assert "has no" in content  # OpenError shown in modal
    assert LedgerEntry.objects.filter(kind="opened").count() == 1  # no extra entry


# ---------------------------------------------------------------------------
# Inventory lock tests (S3)
# ---------------------------------------------------------------------------


def test_locked_character_htmx_open_shows_reason_with_link(
    login, player, club, locked_character, diplomats_pack, club_admin
):
    """HTMX POST for a locked character returns modal with reason and claim link."""
    award(locked_character, diplomats_pack, actor=club_admin)
    c = login(player)
    r = c.post(open_url(club, locked_character, diplomats_pack), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    content = r.content.decode()
    assert "cannot trade yet" in content
    assert "Claim starting items" in content
    assert "Claim now" not in content  # modal has button, not link
    # No opening created
    from items.models import ContainerOpening
    from ledger.models import LedgerEntry

    assert LedgerEntry.objects.filter(kind="opened", character=locked_character).count() == 0
    assert ContainerOpening.objects.filter(character=locked_character).count() == 0


def test_locked_character_plain_open_redirects_with_link(
    login, player, club, locked_character, diplomats_pack, club_admin
):
    """Non-HTMX POST for a locked character redirects with message containing link."""
    award(locked_character, diplomats_pack, actor=club_admin)
    c = login(player)
    r = c.post(open_url(club, locked_character, diplomats_pack))
    assert r.status_code == 302  # redirect to sheet
    # Check the flash message has the link
    from django.contrib.messages import get_messages

    messages_list = list(get_messages(r.wsgi_request))
    assert len(messages_list) == 1
    assert "cannot trade yet" in str(messages_list[0])
    assert "Claim now" in str(messages_list[0])
    assert "<a href=" in str(messages_list[0])


def test_locked_character_gm_and_admin_also_blocked(
    login, club, locked_character, diplomats_pack, game_master, club_admin
):
    """GM and admin also cannot open for a locked character."""
    award(locked_character, diplomats_pack, actor=club_admin)
    for who in [game_master, club_admin]:
        c = login(who)
        r = c.post(open_url(club, locked_character, diplomats_pack), HTTP_HX_REQUEST="true")
        assert r.status_code == 200, f"failed for {who}"
        content = r.content.decode()
        assert "cannot trade yet" in content
        from items.models import ContainerOpening
        from ledger.models import LedgerEntry

        assert LedgerEntry.objects.filter(kind="opened", character=locked_character).count() == 0
        assert ContainerOpening.objects.filter(character=locked_character).count() == 0


def test_unlocked_character_after_claim_can_open(
    login, player, club, locked_character, diplomats_pack, club_admin
):
    """After claiming starting equipment, character can open containers."""
    award(locked_character, diplomats_pack, actor=club_admin)
    locked_character.starting_equipment_claimed = True
    locked_character.save()
    c = login(player)
    r = c.post(open_url(club, locked_character, diplomats_pack), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    content = r.content.decode()
    assert "data-wm-reveal" in content  # success, shows result
    from ledger.models import LedgerEntry

    assert LedgerEntry.objects.filter(kind="opened", character=locked_character).count() == 1


@pytest.mark.story("U974")
def test_htmx_open_done_is_a_close_button_with_new_item_ids(
    login, player, club, character, club_admin
):
    container, rope = fixed_container(club)
    award(character, container, actor=club_admin)
    r = login(player).post(open_url(club, character, container), HTTP_HX_REQUEST="true")
    content = r.content.decode()
    assert 'data-bs-dismiss="modal" data-wm-open-done' in content
    assert f'data-wm-new-items="{rope.pk}"' in content
    assert f'href="{detail_url(club, character)}"' not in content


@pytest.mark.story("U974")
def test_plain_open_keeps_done_link_to_sheet(login, player, club, character, club_admin):
    container, _ = fixed_container(club)
    award(character, container, actor=club_admin)
    r = login(player).post(open_url(club, character, container))
    content = r.content.decode()
    assert f'href="{detail_url(club, character)}"' in content
    assert "data-wm-new-items" not in content


@pytest.mark.story("U974")
def test_htmx_error_open_has_no_new_items(login, player, club, character, club_admin):
    container, _ = fixed_container(club)
    award(character, container, actor=club_admin)
    client = login(player)
    client.post(open_url(club, character, container), HTTP_HX_REQUEST="true")
    r = client.post(open_url(club, character, container), HTTP_HX_REQUEST="true")
    assert "data-wm-new-items" not in r.content.decode()
