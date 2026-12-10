import pytest
from django.urls import reverse

from accounts.models import Membership, User
from player_characters.models import Character, JunkMark
from shops.models import Shop
from shops.services import set_street_layout, set_street_order

pytestmark = [pytest.mark.django_db, pytest.mark.story("S12")]


def u(club):
    return reverse("shops:street_editor", kwargs={"club_slug": club.slug})


@pytest.fixture
def admin_client(club_admin, login):
    return login(club_admin)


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


def test_get_renders_8xn_grid(admin_client, club, street_shops, stall):
    page = admin_client.get(u(club))
    assert page.status_code == 200
    lots = page.context["lots"]
    assert len(lots) > 0 and len(lots) % 8 == 0
    present = [lot["shop"] for lot in lots if lot["shop"]]
    assert set(present) == set(street_shops)
    assert any(lot["stall"] and lot["stall"].pk == stall.pk for lot in lots)


def test_get_shows_shop_stall_and_filler(admin_client, club, street_shops, stall):
    page = admin_client.get(u(club))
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


def test_get_shows_gap_controls_and_limits(admin_client, club, street_shops):
    page = admin_client.get(u(club))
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


def test_get_controls_disabled_when_max_zero(club, admin_client):
    club.street_max_gap = 0
    club.save()
    page = admin_client.get(u(club))
    html = page.content.decode()
    assert "Maximum gap is 0, so no blank lots are allowed" in html
    # All plus/minus buttons disabled
    assert "disabled" in html
    # Submit button disabled
    form_html = html.split('id="street-editor-form"')[1]
    submit_btn = form_html.split('<button type="submit"')[1].split(">")[0]
    assert "disabled" in submit_btn


# --- POST -------------------------------------------------------------------


def test_post_reorders_shops_and_writes_positions(admin_client, club, street_shops):
    a, b, c = street_shops
    r = admin_client.post(u(club), {"shop_order": [str(c.pk), str(a.pk), str(b.pk)]})
    assert r.status_code == 302
    assert r["Location"].endswith(u(club))
    a.refresh_from_db()
    b.refresh_from_db()
    c.refresh_from_db()
    # With all gaps=0 (default), positions are sequential
    assert (a.street_position, b.street_position, c.street_position) == (1, 2, 0)


def test_post_redirects_with_success_message(admin_client, club, street_shops):
    a, b, c = street_shops
    admin_client.post(u(club), {"shop_order": [str(c.pk), str(a.pk), str(b.pk)]})
    assert "Street layout saved" in admin_client.get(u(club)).content.decode()


def test_post_comma_joined_order_reorders_shops(admin_client, club, street_shops):
    # Mimics the JS submitting a single comma-separated shop_order value.
    a, b, c = street_shops
    admin_client.post(u(club), {"shop_order": f"{c.pk},{a.pk},{b.pk}"})
    a.refresh_from_db()
    b.refresh_from_db()
    c.refresh_from_db()
    assert (a.street_position, b.street_position, c.street_position) == (1, 2, 0)


def test_post_saves_in_visual_order(admin_client, club, street_shops):
    a, b, c = street_shops
    admin_client.post(u(club), {"shop_order": [str(c.pk), str(a.pk), str(b.pk)]})
    ordered = [lot["shop"] for lot in admin_client.get(u(club)).context["lots"] if lot["shop"]]
    assert [s.pk for s in ordered] == [c.pk, a.pk, b.pk]


def test_post_with_gaps_writes_positions(admin_client, club, street_shops):
    """Posting gaps produces positions: pos0=g0, pos_i=pos_{i-1}+1+g_i."""
    a, b, c = street_shops
    # Order: A, B, C with gaps [1, 0, 2]
    admin_client.post(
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


def test_post_ignores_unknown_shop_ids(admin_client, club, street_shops, other_shop):
    a, b, c = street_shops
    admin_client.post(
        u(club), {"shop_order": [str(c.pk), str(a.pk), str(other_shop.pk), str(b.pk)]}
    )
    a.refresh_from_db()
    b.refresh_from_db()
    c.refresh_from_db()
    assert (a.street_position, b.street_position, c.street_position) == (1, 2, 0)
    other_shop.refresh_from_db()
    assert other_shop.street_position == 0


def test_post_touches_current_club_only(admin_client, club, other_club, street_shops):
    foreign = Shop.objects.create(club=other_club, name="Foreign", street_position=0)
    order = [str(s.pk) for s in street_shops] + [str(foreign.pk)]
    admin_client.post(u(club), {"shop_order": order})
    foreign.refresh_from_db()
    assert foreign.street_position == 0


def test_post_clamps_gaps_to_limits(admin_client, club, street_shops):
    """Gaps above max or below min are clamped."""
    club.street_min_gap = 1
    club.street_max_gap = 3
    club.save()
    a, b, c = street_shops
    # Send gap 5 (above max) for first shop, gap 0 (below min) for second
    admin_client.post(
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


def test_post_first_shop_min_gap_not_applied(admin_client, club, street_shops):
    """First shop gap is clamped to 0..max, min_gap does not apply."""
    club.street_min_gap = 2
    club.street_max_gap = 4
    club.save()
    a, b, c = street_shops
    admin_client.post(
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


def test_stall_displayed_but_not_reorderable(admin_client, club, street_shops, stall):
    page = admin_client.get(u(club))
    stalls = [lot for lot in page.context["lots"] if lot["stall"]]
    assert len(stalls) == 1
    assert stalls[0]["shop"] is None
    admin_client.post(u(club), {"shop_order": [str(s.pk) for s in street_shops]})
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
    # Order: A (gap 1), B (gap 0)
    # A at pos 1, B at pos 1+1+0=2
    assert a.street_position == 1
    assert b.street_position == 2
    assert foreign.street_position == 0
