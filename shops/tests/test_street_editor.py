import pytest
from django.urls import reverse

from accounts.models import Membership, User
from downtime.models import DowntimeAction
from player_characters.models import Character, JunkMark
from quests.models import Quest
from shops.models import Rotation, Shop, TownFixture
from shops.services import set_street_layout, set_street_order

pytestmark = [pytest.mark.django_db, pytest.mark.story("S12")]


def u(club):
    return reverse("shops:street_editor", kwargs={"club_slug": club.slug})


@pytest.fixture
def other_club_admin(other_club):
    user = User.objects.create_user(
        "other-admin@example.com", password="pw", display_name="Other Admin"
    )
    Membership.objects.create(user=user, club=other_club, is_club_admin=True)
    return user


@pytest.fixture
def street_shops(club):
    a = Shop.objects.create(club=club, name="Alpha", street_position=0)
    b = Shop.objects.create(club=club, name="Bravo", street_position=1, symbol="⚓")
    c = Shop.objects.create(club=club, name="Charlie", street_position=2)
    return a, b, c


@pytest.fixture
def stall(club, other_player, item):
    owner = club.memberships.get(user=other_player)
    character = Character.objects.create(club=club, owner=owner, name="Stallkeeper")
    character.shop_open = True
    character.save()
    from ledger.services import Line, record

    record(character, "award", [Line(item=item, quantity=1)])
    JunkMark.objects.create(character=character, item=item, quantity=1)
    return character


# --- GET --------------------------------------------------------------------


def test_get_renders_8xn_grid(club_admin_client, club, street_shops, stall):
    page = club_admin_client.get(u(club))
    assert page.status_code == 200
    lots = page.context["lots"]
    assert len(lots) > 0 and len(lots) % 8 == 0
    present = [lot["shop"] for lot in lots if lot["shop"]]
    assert set(present) == set(street_shops)
    assert any(lot["stall"] and lot["stall"].pk == stall.pk for lot in lots)


def test_get_shows_shop_stall_and_filler(club_admin_client, club, street_shops, stall):
    page = club_admin_client.get(u(club))
    html = page.content.decode()
    lots = page.context["lots"]
    for shop in street_shops:
        assert shop.name in html
    assert street_shops[1].symbol in html
    assert f"{stall.name}'s stall" in html
    filler = [lot for lot in lots if not lot["shop"] and not lot["stall"]]
    assert len(filler) > 0
    # Count wm-building in the grid only (not in the filler template)
    grid_html = html.split('id="street-editor-grid"')[1].split("</ul>")[0]
    assert grid_html.count('class="wm-building') == len(lots)


def test_get_shows_gap_controls_and_limits(club_admin_client, club, street_shops):
    page = club_admin_client.get(u(club))
    html = page.content.decode()
    # Gap limits note
    assert "Gap limits:" in html
    assert "at least 0, at most 2 blank lots" in html
    assert "/c/club-a/shops/manage/" in html and "street-settings" in html
    # Gap panel with plus/minus buttons
    assert 'id="street-gap-controls"' in html
    for shop in street_shops:
        assert f'aria-label="Remove a blank lot before {shop.name}"' in html
        assert f'aria-label="Add a blank lot before {shop.name}"' in html
    # Submit button should not be disabled (controls enabled)
    form_html = html.split('id="street-editor-form"')[1]
    submit_btn = form_html.split('<button type="submit"')[1].split(">")[0]
    assert "disabled" not in submit_btn
    # Minus buttons for first shop (gap=0, min=0) are disabled - expected behavior


def test_get_controls_disabled_when_max_zero(club, club_admin_client, street_shops):
    club.street_max_gap = 0
    club.save()
    page = club_admin_client.get(u(club))
    html = page.content.decode()
    assert "Maximum gap is 0, so no blank lots are allowed" in html
    # All plus/minus buttons disabled
    assert "disabled" in html
    # Submit button is NOT disabled - admin can still reorder when max_gap=0
    form_html = html.split('id="street-editor-form"')[1]
    submit_btn_open = form_html.split('<button type="submit"')[1].split(">")[0]
    assert "disabled" not in submit_btn_open
    # Button text should say "Save street layout"
    submit_btn_full = form_html.split('<button type="submit"')[1].split("</button>")[0]
    assert "Save street layout" in submit_btn_full


def test_post_reorders_when_max_gap_zero(club_admin_client, club, street_shops):
    """With max_gap=0, gap controls are disabled but Save still works for reordering."""
    club.street_max_gap = 0
    club.save()
    a, b, c = street_shops
    r = club_admin_client.post(u(club), {"shop_order": [str(c.pk), str(a.pk), str(b.pk)]})
    assert r.status_code == 302
    a.refresh_from_db()
    b.refresh_from_db()
    c.refresh_from_db()
    assert (a.street_position, b.street_position, c.street_position) == (1, 2, 0)


def test_open_shop_has_no_closed_class(club_admin_client, club, street_shops):
    """An open shop in the editor grid must not have wm-street-lot--closed class."""
    from datetime import date

    from shops.models import Rotation

    rot = Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1))
    rot.shops.add(*street_shops)

    page = club_admin_client.get(u(club))
    html = page.content.decode()
    # All shops are open, none should have closed class
    for shop in street_shops:
        assert f'data-place-key="shop:{shop.pk}"' in html
        assert 'data-open="1"' in html
    # wm-street-lot--closed should not appear for any open shop
    assert "wm-street-lot--closed" not in html


def test_shop_name_with_apostrophe_renders_correctly(club_admin_client, club):
    """A shop name with an apostrophe/quote renders correctly in aria-labels
    and grid signs (escapejs must not be used for HTML attributes)."""
    from datetime import date

    from shops.models import Rotation, Shop

    club.street_min_gap = 0
    club.street_max_gap = 2
    club.save()

    shop = Shop.objects.create(club=club, name='Bob\'s "Wares" <b>Shop</b>', street_position=0)

    rot = Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1))
    rot.shops.add(shop)

    page = club_admin_client.get(u(club))
    html = page.content.decode()

    # Django HTML-escapes the name in attributes (e.g. &#x27; for ', &quot; for ").
    # The browser decodes it back when reading via DOM - that's correct.
    # The key point: escapejs must NOT be used (it would emit \' in HTML attrs).
    assert "Bob&#x27;s" in html
    assert "&quot;Wares&quot;" in html
    assert "&lt;b&gt;Shop&lt;/b&gt;" in html
    # The shop name should appear as text in the grid sign (HTML-escaped there too)
    assert "Bob&#x27;s" in html
    assert "&quot;Wares&quot;" in html


def test_save_without_changes_keeps_player_street_min_gap_closed_shop(club_admin_client, club):
    """With min_gap=1 and a closed shop, posting the editor's own order/gaps
    leaves positions and player street unchanged (no-op save).
    Regression test: server clamp differs from player-side merge of closed shop.
    """
    from datetime import date

    from django.utils import timezone

    from shops.models import Rotation
    from shops.services import open_shops
    from shops.views.browse import street_lots, street_stalls

    club.street_min_gap = 1
    club.street_max_gap = 2
    club.save()

    a = Shop.objects.create(club=club, name="A", street_position=0)
    b = Shop.objects.create(club=club, name="B", street_position=1)
    c = Shop.objects.create(club=club, name="C", street_position=2)

    # B is closed today
    today = timezone.localdate()
    rot = Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1))
    rot.shops.add(a, c)

    # Get current player street (closed shop B vanishes, gaps merge)
    open_shop_list = list(open_shops(club, today))
    stalls = street_stalls(club)
    before_lots = street_lots(
        open_shop_list,
        stalls,
        min_gap=club.street_min_gap,
        max_gap=club.street_max_gap,
        stall_gap=club.street_stall_gap,
    )
    before_positions = {s.pk: s.street_position for s in [a, b, c]}

    # POST the editor's own order and gaps (what the editor would send back)
    editor_order = [str(a.pk), str(b.pk), str(c.pk)]
    # Effective gaps: A=0 (first), B=max(1,min(1-0-1,2))=0, C=max(1,min(2-1-1,2))=0
    # But player sees: A, gap=clamp(2-0-1,1,2)=1, C
    club_admin_client.post(
        u(club),
        {
            "shop_order": editor_order,
            f"gap_{a.pk}": "0",
            f"gap_{b.pk}": "0",
            f"gap_{c.pk}": "0",
        },
    )

    # Positions should be unchanged (no-op save)
    a.refresh_from_db()
    b.refresh_from_db()
    c.refresh_from_db()
    after_positions = {s.pk: s.street_position for s in [a, b, c]}
    assert before_positions == after_positions

    # Player street should be identical
    after_lots = street_lots(
        open_shops(club, today),
        stalls,
        min_gap=club.street_min_gap,
        max_gap=club.street_max_gap,
        stall_gap=club.street_stall_gap,
    )
    assert len(before_lots) == len(after_lots)
    for b_lot, a_lot in zip(before_lots, after_lots, strict=False):
        if b_lot["shop"] and a_lot["shop"]:
            assert b_lot["shop"].pk == a_lot["shop"].pk
        elif b_lot["stall"] and a_lot["stall"]:
            assert b_lot["stall"].pk == a_lot["stall"].pk
        else:
            assert b_lot["shape"] == a_lot["shape"]


# --- POST -------------------------------------------------------------------


def test_post_reorders_shops_and_writes_positions(club_admin_client, club, street_shops):
    a, b, c = street_shops
    # Post with non-uniform gaps so a gap reset would be visible
    r = club_admin_client.post(
        u(club),
        {
            "shop_order": [str(c.pk), str(a.pk), str(b.pk)],
            f"gap_{c.pk}": "0",
            f"gap_{a.pk}": "2",
            f"gap_{b.pk}": "1",
        },
    )
    assert r.status_code == 302
    assert r["Location"].endswith(u(club))
    a.refresh_from_db()
    b.refresh_from_db()
    c.refresh_from_db()
    # pos0(c)=0, pos1(a)=0+1+2=3, pos2(b)=3+1+1=5
    assert (a.street_position, b.street_position, c.street_position) == (3, 5, 0)


def test_post_redirects_with_success_message(club_admin_client, club, street_shops):
    a, b, c = street_shops
    club_admin_client.post(u(club), {"shop_order": [str(c.pk), str(a.pk), str(b.pk)]})
    assert "Street layout saved" in club_admin_client.get(u(club)).content.decode()


def test_post_comma_joined_order_reorders_shops(club_admin_client, club, street_shops):
    # Mimics the JS submitting a single comma-separated shop_order value.
    a, b, c = street_shops
    club_admin_client.post(
        u(club),
        {
            "shop_order": f"{c.pk},{a.pk},{b.pk}",
            f"gap_{c.pk}": "1",
            f"gap_{a.pk}": "0",
            f"gap_{b.pk}": "2",
        },
    )
    a.refresh_from_db()
    b.refresh_from_db()
    c.refresh_from_db()
    # pos0(c)=1, pos1(a)=1+1+0=2, pos2(b)=2+1+2=5
    assert (a.street_position, b.street_position, c.street_position) == (2, 5, 1)


def test_post_saves_in_visual_order(club_admin_client, club, street_shops):
    a, b, c = street_shops
    club_admin_client.post(u(club), {"shop_order": [str(c.pk), str(a.pk), str(b.pk)]})
    ordered = [lot["shop"] for lot in club_admin_client.get(u(club)).context["lots"] if lot["shop"]]
    assert [s.pk for s in ordered] == [c.pk, a.pk, b.pk]


def test_post_with_gaps_writes_positions(club_admin_client, club, street_shops):
    """Posting gaps produces positions: pos0=g0, pos_i=pos_{i-1}+1+g_i."""
    a, b, c = street_shops
    # Order: A, B, C with gaps [1, 0, 2]
    club_admin_client.post(
        u(club),
        {
            "shop_order": [str(a.pk), str(b.pk), str(c.pk)],
            f"gap_{a.pk}": "1",
            f"gap_{b.pk}": "0",
            f"gap_{c.pk}": "2",
        },
    )
    a.refresh_from_db()
    b.refresh_from_db()
    c.refresh_from_db()
    # pos0 = 1, pos1 = 1+1+0 = 2, pos2 = 2+1+2 = 5
    assert a.street_position == 1
    assert b.street_position == 2
    assert c.street_position == 5


def test_post_ignores_unknown_shop_ids(club_admin_client, club, street_shops, other_shop):
    a, b, c = street_shops
    club_admin_client.post(
        u(club),
        {
            "shop_order": [str(c.pk), str(a.pk), str(other_shop.pk), str(b.pk)],
            f"gap_{c.pk}": "0",
            f"gap_{a.pk}": "1",
            f"gap_{b.pk}": "2",
        },
    )
    a.refresh_from_db()
    b.refresh_from_db()
    c.refresh_from_db()
    # other_shop ignored: order is C, A, B with gaps 0, 1, 2
    # pos0(c)=0, pos1(a)=0+1+1=2, pos2(b)=2+1+2=5
    assert (a.street_position, b.street_position, c.street_position) == (2, 5, 0)
    other_shop.refresh_from_db()
    assert other_shop.street_position == 0


def test_post_touches_current_club_only(club_admin_client, club, other_club, street_shops):
    foreign = Shop.objects.create(club=other_club, name="Foreign", street_position=0)
    order = [str(s.pk) for s in street_shops] + [str(foreign.pk)]
    club_admin_client.post(u(club), {"shop_order": order})
    foreign.refresh_from_db()
    assert foreign.street_position == 0


def test_post_clamps_gaps_to_limits(club_admin_client, club, street_shops):
    """Gaps above max or below min are clamped."""
    club.street_min_gap = 1
    club.street_max_gap = 3
    club.save()
    a, b, c = street_shops
    # Send gap 5 (above max) for first shop, gap 0 (below min) for second
    club_admin_client.post(
        u(club),
        {
            "shop_order": [str(a.pk), str(b.pk), str(c.pk)],
            f"gap_{a.pk}": "5",  # clamped to max=3
            f"gap_{b.pk}": "0",  # clamped to min=1
            f"gap_{c.pk}": "2",
        },
    )
    a.refresh_from_db()
    b.refresh_from_db()
    c.refresh_from_db()
    assert a.street_position == 3  # clamped to max
    assert b.street_position == 5  # 3+1+1
    assert c.street_position == 8  # 5+1+2


def test_post_first_shop_min_gap_not_applied(club_admin_client, club, street_shops):
    """First shop gap is clamped to 0..max, min_gap does not apply."""
    club.street_min_gap = 2
    club.street_max_gap = 4
    club.save()
    a, b, c = street_shops
    club_admin_client.post(
        u(club),
        {
            "shop_order": [str(a.pk), str(b.pk), str(c.pk)],
            f"gap_{a.pk}": "0",  # allowed for first shop
            f"gap_{b.pk}": "3",
            f"gap_{c.pk}": "3",
        },
    )
    a.refresh_from_db()
    b.refresh_from_db()
    c.refresh_from_db()
    assert a.street_position == 0
    assert b.street_position == 4  # 0+1+3
    assert c.street_position == 8  # 4+1+3


# --- stalls -----------------------------------------------------------------


def test_stall_displayed_but_not_reorderable(club_admin_client, club, street_shops, stall):
    page = club_admin_client.get(u(club))
    stalls = [lot for lot in page.context["lots"] if lot["stall"]]
    assert len(stalls) == 1
    assert stalls[0]["shop"] is None
    club_admin_client.post(u(club), {"shop_order": [str(s.pk) for s in street_shops]})
    stall.refresh_from_db()
    assert stall.shop_open
    assert JunkMark.objects.filter(character=stall).exists()


# --- permissions ------------------------------------------------------------


@pytest.mark.parametrize("role", ["player", "game_master"])
def test_non_admins_403(role, request, club, login):
    user = request.getfixturevalue(role)
    assert login(user).get(u(club)).status_code == 403
    assert login(user).post(u(club), {"shop_order": []}).status_code == 403


def test_site_admin_ok(site_admin, login, club):
    assert login(site_admin).get(u(club)).status_code == 200


def test_other_club_admin_403(other_club_admin, club, login):
    # Non-members get 404 from club middleware; other-club admins are not members here.
    assert login(other_club_admin).get(u(club)).status_code in (403, 404)


# --- service ----------------------------------------------------------------


def test_set_street_order_writes_sequential_positions(club, street_shops):
    a, b, c = street_shops
    set_street_order(club, [c.pk, a.pk, b.pk])
    a.refresh_from_db()
    b.refresh_from_db()
    c.refresh_from_db()
    assert (a.street_position, b.street_position, c.street_position) == (1, 2, 0)


def test_set_street_order_is_club_scoped(club, other_club, street_shops):
    foreign = Shop.objects.create(club=other_club, name="Foreign", street_position=0)
    set_street_order(club, [foreign.pk, street_shops[0].pk])
    foreign.refresh_from_db()
    assert foreign.street_position == 0


def test_set_street_layout_writes_positions_from_gaps(club, street_shops):
    a, b, c = street_shops
    set_street_layout(club, [a.pk, b.pk, c.pk], gaps=[1, 0, 2], min_gap=0, max_gap=2)
    a.refresh_from_db()
    b.refresh_from_db()
    c.refresh_from_db()
    assert a.street_position == 1
    assert b.street_position == 2
    assert c.street_position == 5


def test_set_street_layout_fallback_to_current_gaps(club, street_shops):
    """Missing gaps fall back to current effective gaps."""
    a, b, c = street_shops
    # First set some positions
    set_street_layout(club, [a.pk, b.pk, c.pk], gaps=[2, 1, 0], min_gap=0, max_gap=2)
    # Then reorder without sending gaps - should keep the slot gaps
    set_street_layout(club, [c.pk, a.pk, b.pk], gaps=None, min_gap=0, max_gap=2)
    a.refresh_from_db()
    b.refresh_from_db()
    c.refresh_from_db()
    # Slot 0 gap=2 (was before A), slot 1 gap=1 (was before B), slot 2 gap=0 (was before C)
    # New order: C, A, B
    # C at pos 2, A at pos 2+1+1=4, B at pos 4+1+0=5
    assert c.street_position == 2
    assert a.street_position == 4
    assert b.street_position == 5


def test_set_street_layout_clamps_gaps(club, street_shops):
    a, b, c = street_shops
    set_street_layout(club, [a.pk, b.pk, c.pk], gaps=[5, -1, 1], min_gap=1, max_gap=3)
    a.refresh_from_db()
    b.refresh_from_db()
    c.refresh_from_db()
    # First gap clamped to max=3, second to min=1, third=1
    assert a.street_position == 3
    assert b.street_position == 5  # 3+1+1
    assert c.street_position == 7  # 5+1+1


def test_set_street_layout_ignores_foreign_and_duplicate_ids(club, other_club, street_shops):
    a, b, c = street_shops
    foreign = Shop.objects.create(club=other_club, name="Foreign", street_position=0)
    set_street_layout(club, [foreign.pk, a.pk, a.pk, b.pk], gaps=[1, 0, 2, 0], min_gap=0, max_gap=2)
    a.refresh_from_db()
    b.refresh_from_db()
    c.refresh_from_db()
    foreign.refresh_from_db()
    # Foreign ignored, duplicate A ignored
    # Order: A (gap 0 from index 1), B (gap 0 from index 3)
    # A at pos 0, B at pos 0+1+0=1
    assert a.street_position == 0
    assert b.street_position == 1
    assert foreign.street_position == 0


# --- Player street / closed shop merge ---


def test_player_street_merges_closed_shop_gaps(club):
    """Player street merges closed shop and its surrounding blanks into one gap.
    A at 0, B(closed) at 1, C at 2 with min_gap=0, max_gap=2.
    Editor sees: A, 0 blanks, B, 0 blanks, C.
    Players see: A, clamp(2-0-1, 0, 2)=1 blank, C.
    """
    from datetime import date

    from shops.services import open_shops
    from shops.views.browse import street_lots

    club.street_min_gap = 0
    club.street_max_gap = 2
    club.save()

    a = Shop.objects.create(club=club, name="A", street_position=0)
    b = Shop.objects.create(club=club, name="B", street_position=1)
    c = Shop.objects.create(club=club, name="C", street_position=2)

    # Rotation where B is closed today
    today = date(2030, 6, 15)
    rot_open = Rotation.objects.create(club=club, name="Open", open_date=date(2030, 1, 1))
    rot_open.shops.add(a, c)
    rot_closed = Rotation.objects.create(
        club=club, name="Closed", open_date=date(2030, 1, 1), close_date=date(2030, 6, 1)
    )
    rot_closed.shops.add(b)

    # Editor view: all shops with their slot gaps
    all_shops = [a, b, c]
    editor_lots = street_lots(all_shops, min_gap=0, max_gap=2)
    editor_shops = [lot["shop"] for lot in editor_lots if lot["shop"]]
    editor_gaps = []
    prev = -1
    for s in all_shops:
        if prev < 0:
            editor_gaps.append(max(0, min(s.street_position, 2)))
        else:
            editor_gaps.append(max(0, min(s.street_position - prev - 1, 2)))
        prev = s.street_position
    assert editor_gaps == [0, 0, 0]
    assert [s.name for s in editor_shops] == ["A", "B", "C"]

    # Player view: only open shops, gaps merged
    open_shop_list = list(open_shops(club, today))
    player_lots = street_lots(open_shop_list, min_gap=0, max_gap=2)
    player_shops = [lot["shop"] for lot in player_lots if lot["shop"]]
    # Count blanks between A and C
    idx_a = next(i for i, lot in enumerate(player_lots) if lot.get("shop") == a)
    idx_c = next(i for i, lot in enumerate(player_lots) if lot.get("shop") == c)
    assert idx_c - idx_a - 1 == 1  # one blank between A and C
    assert [s.name for s in player_shops] == ["A", "C"]


# --- No-op save ---


def test_save_without_changes_keeps_player_street(club_admin_client, club, street_shops):
    """Opening editor and saving without changes leaves the street players see unchanged."""
    from datetime import date

    from django.utils import timezone

    from shops.models import Rotation
    from shops.views.browse import effective_gaps, open_shops, street_lots, street_stalls

    a, b, c = street_shops
    # Ensure all shops are open for today
    today = timezone.localdate()
    rot = Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1))
    rot.shops.add(a, b, c)

    # Get current player street lots (all shops are open)
    open_shop_list = list(open_shops(club, today))
    stalls = street_stalls(club)
    before_lots = street_lots(
        open_shop_list,
        stalls,
        min_gap=club.street_min_gap,
        max_gap=club.street_max_gap,
        stall_gap=club.street_stall_gap,
    )
    before_shop_order = [lot["shop"].pk for lot in before_lots if lot["shop"]]
    # Use effective_gaps which works on all club shops in street order
    all_shops_ordered = list(
        open_shops(club, today).order_by("street_position", "name", "keeper_name", "id")
    )
    before_gaps = effective_gaps(
        all_shops_ordered, min_gap=club.street_min_gap, max_gap=club.street_max_gap
    )

    # POST the same order and gaps
    club_admin_client.post(
        u(club),
        {
            "shop_order": [str(a.pk), str(b.pk), str(c.pk)],
            f"gap_{a.pk}": str(before_gaps[0]),
            f"gap_{b.pk}": str(before_gaps[1]),
            f"gap_{c.pk}": str(before_gaps[2]),
        },
    )

    # Reload and check player street is identical
    a.refresh_from_db()
    b.refresh_from_db()
    c.refresh_from_db()
    open_shop_list_after = list(open_shops(club, today))
    after_lots = street_lots(
        open_shop_list_after,
        stalls,
        min_gap=club.street_min_gap,
        max_gap=club.street_max_gap,
        stall_gap=club.street_stall_gap,
    )
    after_shop_order = [lot["shop"].pk for lot in after_lots if lot["shop"]]
    assert before_shop_order == after_shop_order
    # The lots list should be identical
    assert len(before_lots) == len(after_lots)
    for b_lot, a_lot in zip(before_lots, after_lots, strict=False):
        if b_lot["shop"] and a_lot["shop"]:
            assert b_lot["shop"].pk == a_lot["shop"].pk
        elif b_lot["stall"] and a_lot["stall"]:
            assert b_lot["stall"].pk == a_lot["stall"].pk
        else:
            assert b_lot["shape"] == a_lot["shape"]


# --- Post with gaps checks street_lots ---


def test_post_gaps_produces_correct_street_lots(club_admin_client, club, street_shops):
    """Post a layout with gaps and verify both positions and street_lots output."""
    from datetime import date

    from django.utils import timezone

    from shops.models import Rotation
    from shops.services import open_shops
    from shops.views.browse import street_lots, street_stalls

    a, b, c = street_shops
    # Ensure all shops are open for today
    today = timezone.localdate()
    rot = Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1))
    rot.shops.add(a, b, c)

    # Order: A, B, C with gaps [1, 0, 2]
    club_admin_client.post(
        u(club),
        {
            "shop_order": [str(a.pk), str(b.pk), str(c.pk)],
            f"gap_{a.pk}": "1",
            f"gap_{b.pk}": "0",
            f"gap_{c.pk}": "2",
        },
    )
    a.refresh_from_db()
    b.refresh_from_db()
    c.refresh_from_db()
    assert a.street_position == 1
    assert b.street_position == 2
    assert c.street_position == 5

    # Verify street_lots produces the expected blanks
    today = timezone.localdate()
    open_shop_list = list(open_shops(club, today))
    stalls = street_stalls(club)
    lots = street_lots(
        open_shop_list,
        stalls,
        min_gap=club.street_min_gap,
        max_gap=club.street_max_gap,
        stall_gap=club.street_stall_gap,
    )
    shop_lots = [lot for lot in lots if lot["shop"]]
    assert len(shop_lots) == 3
    # Find indices of shops
    idx_a = next(i for i, lot in enumerate(lots) if lot.get("shop") == a)
    idx_b = next(i for i, lot in enumerate(lots) if lot.get("shop") == b)
    idx_c = next(i for i, lot in enumerate(lots) if lot.get("shop") == c)
    # Blanks before A: idx_a = 1 (gap=1)
    assert idx_a == 1
    # Blanks between A and B: idx_b - idx_a - 1 = 0 (gap=0)
    assert idx_b - idx_a - 1 == 0
    # Blanks between B and C: idx_c - idx_b - 1 = 2 (gap=2)
    assert idx_c - idx_b - 1 == 2


# --- Multi-kind GET -----------------------------------------------------------------


def test_get_lists_all_place_kinds(club_admin_client, club, street_shops):
    """GET shows shops, quests, downtime, cartographer and graveyard in one list."""
    from datetime import date, timedelta

    from django.utils import timezone

    a, b, c = street_shops
    today = timezone.localdate()

    # Make all shops open
    rot = Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1))
    rot.shops.add(a, b, c)

    # Create a live quest
    quest = Quest.objects.create(
        club=club,
        name="Find the Orb",
        start_date=today - timedelta(days=1),
        end_date=today + timedelta(days=1),
    )

    # Create a live downtime action
    action = DowntimeAction.objects.create(
        club=club,
        name="Training",
        start_date=today - timedelta(days=1),
        end_date=today + timedelta(days=1),
    )

    page = club_admin_client.get(u(club))
    assert page.status_code == 200
    html = page.content.decode()

    # All places should appear in the gap panel
    for shop in street_shops:
        assert shop.name in html
    assert quest.name in html
    assert action.name in html
    assert "Cartographer" in html
    assert "Graveyard" in html

    # Kind labels for non-shop places
    assert "Quest" in html
    assert "Downtime" in html


def test_get_hidden_places_show_badges(club_admin_client, club, street_shops):
    """Hidden places (closed, upcoming, ended, full) show status badges."""
    from datetime import date, timedelta

    from django.utils import timezone

    a, b, c = street_shops
    today = timezone.localdate()

    # Make shops A and C open, but NOT B
    rot = Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1))
    rot.shops.add(a, c)

    # Create a closed rotation covering only B
    rot_closed = Rotation.objects.create(
        club=club,
        name="Closed",
        open_date=date(2000, 1, 1),
        close_date=today - timedelta(days=1),
    )
    rot_closed.shops.add(b)

    # Create an upcoming quest
    Quest.objects.create(
        club=club,
        name="Future Quest",
        start_date=today + timedelta(days=30),
        end_date=today + timedelta(days=60),
    )

    page = club_admin_client.get(u(club))
    html = page.content.decode()

    # Closed shop shows badge
    assert "Closed" in html
    # Upcoming quest shows badge
    assert "Upcoming" in html


# --- Multi-kind POST -----------------------------------------------------------------


def test_post_place_order_persists_across_kinds(club_admin_client, club, street_shops):
    """POST place_order with mixed kinds writes street_position on each kind."""
    from datetime import date, timedelta

    from django.utils import timezone

    a, b, c = street_shops
    today = timezone.localdate()

    # Make all shops open
    rot = Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1))
    rot.shops.add(a, b, c)

    # Create a live quest and downtime action
    quest = Quest.objects.create(
        club=club,
        name="Find the Orb",
        start_date=today - timedelta(days=1),
        end_date=today + timedelta(days=1),
    )
    action = DowntimeAction.objects.create(
        club=club,
        name="Training",
        start_date=today - timedelta(days=1),
        end_date=today + timedelta(days=1),
    )

    # Post mixed order: quest, shop A, cartographer, downtime, shop B, graveyard
    place_order = [
        f"quest:{quest.pk}",
        f"shop:{a.pk}",
        "cartographer",
        f"downtime:{action.pk}",
        f"shop:{b.pk}",
        "graveyard",
    ]

    club_admin_client.post(
        u(club),
        {
            "place_order": place_order,
            "gap_" + f"quest:{quest.pk}": "0",
            "gap_" + f"shop:{a.pk}": "1",
            "gap_cartographer": "0",
            "gap_" + f"downtime:{action.pk}": "2",
            "gap_" + f"shop:{b.pk}": "0",
            "gap_graveyard": "0",
        },
    )

    # Verify positions were written
    a.refresh_from_db()
    b.refresh_from_db()
    quest.refresh_from_db()
    action.refresh_from_db()

    # Order: quest(pos 0), A(pos 1+1+0=2), cartographer(pos 2+1+0=3),
    #   action(pos 3+1+2=6), B(pos 6+1+0=7), graveyard(pos 7+1+0=8)
    assert quest.street_position == 0
    assert a.street_position == 2
    assert b.street_position == 7


def test_post_shop_order_legacy_works(club_admin_client, club, street_shops):
    """Legacy shop_order with bare shop IDs still works."""
    a, b, c = street_shops

    club_admin_client.post(
        u(club),
        {
            "shop_order": [str(c.pk), str(a.pk), str(b.pk)],
        },
    )
    a.refresh_from_db()
    b.refresh_from_db()
    c.refresh_from_db()
    assert (a.street_position, b.street_position, c.street_position) == (1, 2, 0)


def test_post_place_order_ignores_invalid_and_foreign(club_admin_client, club, street_shops):
    """POST place_order ignores invalid keys and foreign-club places."""
    from datetime import date

    from django.utils import timezone

    a, b, c = street_shops
    timezone.localdate()

    rot = Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1))
    rot.shops.add(a, b, c)

    # Foreign shop (different club)
    Shop.objects.create(
        club=club,  # Same club for simplicity
        name="Foreign",
        street_position=0,
    )
    # Actually create a shop in another club
    from accounts.models import Club

    other_club = Club.objects.create(name="Other Club", slug="other-club")
    foreign = Shop.objects.create(club=other_club, name="Foreign", street_position=0)

    # Post with foreign key and invalid key
    club_admin_client.post(
        u(club),
        {
            "place_order": [
                str(foreign.pk),  # foreign - ignored
                f"shop:{a.pk}",  # valid
                "invalid:key",  # invalid - ignored
                f"shop:{b.pk}",  # valid
                "cartographer",  # valid fixture
                "graveyard",  # valid fixture
            ],
            "gap_" + f"shop:{a.pk}": "0",
            "gap_" + f"shop:{b.pk}": "1",
            "gap_cartographer": "0",
            "gap_graveyard": "0",
        },
    )

    a.refresh_from_db()
    b.refresh_from_db()
    foreign.refresh_from_db()

    # Foreign unchanged
    assert foreign.street_position == 0
    # Valid shops written: A at pos 0, B at pos 0+1+1=2
    assert a.street_position == 0
    assert b.street_position == 2


def test_post_fixture_building_saves(club_admin_client, club, street_shops):
    """POST saves building changes for cartographer and graveyard fixtures."""
    a, b, c = street_shops

    club_admin_client.post(
        u(club),
        {
            "place_order": [f"shop:{a.pk}"],
            "gap_" + f"shop:{a.pk}": "0",
            "cartographer-building": "tower",
            "graveyard-building": "chapel",
        },
    )

    cartographer = TownFixture.objects.get(club=club, kind="cartographer")
    graveyard = TownFixture.objects.get(club=club, kind="graveyard")
    assert cartographer.building == "tower"
    assert graveyard.building == "chapel"


def test_fixtures_not_deletable_or_duplicable(club_admin_client, club, street_shops):
    """Cartographer and graveyard cannot be deleted or duplicated via POST."""
    a, b, c = street_shops

    # Try to post with duplicate fixture keys
    club_admin_client.post(
        u(club),
        {
            "place_order": [
                f"shop:{a.pk}",
                "cartographer",
                "cartographer",  # duplicate - ignored
                "graveyard",
                "graveyard",  # duplicate - ignored
            ],
            "gap_" + f"shop:{a.pk}": "0",
            "gap_cartographer": "0",
            "gap_graveyard": "0",
        },
    )

    # Fixtures still exist (not deleted)
    assert TownFixture.objects.filter(club=club, kind="cartographer").count() == 1
    assert TownFixture.objects.filter(club=club, kind="graveyard").count() == 1


# --- Permissions -------------------------------------------------------------------


@pytest.mark.parametrize("role", ["player", "game_master"])
def test_non_admin_cannot_access_editor(role, request, club, login):
    """Non-admins get 403 on street editor."""
    user = request.getfixturevalue(role)
    assert login(user).get(u(club)).status_code == 403
    assert login(user).post(u(club), {"place_order": []}).status_code == 403


@pytest.mark.story("U243")
def test_get_gap_rows_use_gap_not_absolute_position(club_admin_client, club):
    club.street_min_gap = 0
    club.street_max_gap = 3
    club.save()
    Shop.objects.create(club=club, name="Alpha", street_position=0)
    Quest.objects.create(club=club, name="Middle quest", street_position=2)
    Shop.objects.create(club=club, name="Bravo", street_position=4)
    page = club_admin_client.get(u(club))
    rows = page.context["gap_rows"]
    assert [r["gap"] for r in rows] == [0, 1, 1, 0, 0]


@pytest.mark.story("U660")
def test_empty_street_shows_panel(club, club_admin, login, monkeypatch):
    monkeypatch.setattr("shops.views.manage.town_places", lambda club, today: [])
    html = login(club_admin).get(u(club)).content.decode()
    assert "wm-empty--compact" in html
    assert "No shops or club places yet" in html


@pytest.mark.story("U643")
def test_manage_list_street_editor_in_header(club, club_admin, login):
    html = (
        login(club_admin)
        .get(reverse("shops:manage_list", kwargs={"club_slug": club.slug}))
        .content.decode()
    )
    actions = html.split("wm-page-actions", 1)[1].split("</header>", 1)[0]
    assert "Street editor" in actions
    assert "New shop" in actions
