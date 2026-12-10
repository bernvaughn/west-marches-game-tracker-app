"""Tests for the coin range in the item form and admin (Slice S3)."""

import pytest
from django.urls import reverse

from items.models import Item
from items.tests.factories import make_coin_bag, make_container

pytestmark = [pytest.mark.story("S3"), pytest.mark.django_db]


def url(name, club, *args):
    return reverse(f"items:{name}", args=[club.slug, *args])


def form(**kw):
    return {
        "name": "Test Item",
        "description": "",
        "traits": "",
        "details": "",
        "gm_details": "",
        "rarity": "",
        "magic_type": "",
        "value_pp": "",
        "value_gp": "",
        "value_sp": "",
        "value_cp": "",
        **kw,
    }


def container_form_data(**extra):
    """Base form data for a container with no slots."""
    base = form(
        is_container="on",
        name="Container",
        **{
            "slots-TOTAL_FORMS": "0",
            "slots-INITIAL_FORMS": "0",
        },
    )
    base.update(extra)
    return base


# ---------------------------------------------------------------------------
# Form field presence
# ---------------------------------------------------------------------------


def test_edit_page_of_container_shows_coin_fields(login, club_admin, club):
    """Edit page of a container shows the three coin fields."""
    c = login(club_admin)
    container = make_container(club, "Container")
    r = c.get(url("edit", club, container.pk))
    assert r.status_code == 200
    assert b"Smallest coin amount" in r.content
    assert b"Largest coin amount" in r.content
    assert b"Round to" in r.content


def test_create_modal_shows_no_coin_fields(login, club_admin, club):
    """Create modal shows no coin fields and no container toggle."""
    c = login(club_admin)
    r = c.get(url("create", club))
    assert r.status_code == 200
    assert b"Smallest coin amount" not in r.content
    assert b"Largest coin amount" not in r.content
    assert b"Round to" not in r.content
    assert b"Is container" not in r.content


# ---------------------------------------------------------------------------
# Save container with range
# ---------------------------------------------------------------------------


def test_save_container_with_range_and_step_no_slots(login, club_admin, club):
    """Save container with range, step and no slots: 302, DB holds copper values."""
    c = login(club_admin)
    container = make_container(club, "Container")
    # 5 gp to 50 gp, rounded to 25 gp
    post = container_form_data(
        coins_min_pp="0",
        coins_min_gp="5",
        coins_min_sp="0",
        coins_min_cp="0",
        coins_max_pp="0",
        coins_max_gp="50",
        coins_max_sp="0",
        coins_max_cp="0",
        coins_round_pp="0",
        coins_round_gp="25",
        coins_round_sp="0",
        coins_round_cp="0",
    )
    r = c.post(url("edit", club, container.pk), post)
    assert r.status_code == 302, f"Form errors: {r.content}"
    container.refresh_from_db()
    assert container.coins_min_cp == 500  # 5 gp
    assert container.coins_max_cp == 5000  # 50 gp
    assert container.coins_round_cp == 2500  # 25 gp


def test_min_zero_with_max_5gp_saves(login, club_admin, club):
    """Min = 0 with max 5 gp saves (0 stored, not None)."""
    c = login(club_admin)
    container = make_container(club, "Container")
    post = container_form_data(
        coins_min_pp="0",
        coins_min_gp="0",
        coins_min_sp="0",
        coins_min_cp="0",
        coins_max_pp="0",
        coins_max_gp="5",
        coins_max_sp="0",
        coins_max_cp="0",
    )
    r = c.post(url("edit", club, container.pk), post)
    assert r.status_code == 302
    container.refresh_from_db()
    assert container.coins_min_cp == 0
    assert container.coins_max_cp == 500


def test_all_blank_saves_as_none(login, club_admin, club):
    """All blank saves as None (no range) when container has slots."""
    c = login(club_admin)
    container = make_container(club, "Container")
    # Add a slot so container validation passes
    from items.tests.factories import add_slot

    item = Item.objects.create(club=club, name="Item", value_cp=1)
    add_slot(container, [(item, 1, 1, 1)], position=0)

    post = container_form_data(
        coins_min_pp="",
        coins_min_gp="",
        coins_min_sp="",
        coins_min_cp="",
        coins_max_pp="",
        coins_max_gp="",
        coins_max_sp="",
        coins_max_cp="",
        coins_round_pp="",
        coins_round_gp="",
        coins_round_sp="",
        coins_round_cp="",
        **{
            "slots-TOTAL_FORMS": "1",
            "slots-INITIAL_FORMS": "1",
            "slots-0-id": str(container.slots.first().pk),
            "slots-0-chance_pct": "100",
            "slots-0-unknown": "",
            "slots-0-position": "0",
            "slots-0-opts-TOTAL_FORMS": "1",
            "slots-0-opts-INITIAL_FORMS": "1",
            "slots-0-opts-0-id": str(container.slots.first().options.first().pk),
            "slots-0-opts-0-item": str(item.pk),
            "slots-0-opts-0-qty_min": "1",
            "slots-0-opts-0-qty_max": "1",
            "slots-0-opts-0-weight": "1",
        },
    )
    r = c.post(url("edit", club, container.pk), post)
    assert r.status_code == 302
    container.refresh_from_db()
    assert container.coins_min_cp is None
    assert container.coins_max_cp is None
    assert container.coins_round_cp is None


def test_container_with_no_range_and_no_slots_fails(login, club_admin, club):
    """A container with no range and no slots still fails with the container error."""
    c = login(club_admin)
    container = make_container(club, "Container")
    post = container_form_data(
        coins_min_pp="",
        coins_min_gp="",
        coins_min_sp="",
        coins_min_cp="",
        coins_max_pp="",
        coins_max_gp="",
        coins_max_sp="",
        coins_max_cp="",
        coins_round_pp="",
        coins_round_gp="",
        coins_round_sp="",
        coins_round_cp="",
    )
    r = c.post(url("edit", club, container.pk), post)
    assert r.status_code == 200  # Re-renders with error
    assert b"A container needs at least one slot or a coin range" in r.content


# ---------------------------------------------------------------------------
# Rule errors on right field
# ---------------------------------------------------------------------------


def test_rule_min_only_errors_on_min(login, club_admin, club):
    """Min only (no max) shows error on min field."""
    c = login(club_admin)
    container = make_container(club, "Container")
    post = container_form_data(
        coins_min_pp="0",
        coins_min_gp="5",
        coins_min_sp="0",
        coins_min_cp="0",
        # max blank
    )
    r = c.post(url("edit", club, container.pk), post)
    assert r.status_code == 200
    form = r.context["form"]
    assert b"A coin range needs both a min and a max amount" in r.content
    assert "coins_max" in form.errors
    assert "A coin range needs both a min and a max amount" in str(form.errors["coins_max"])
    assert not form.non_field_errors()


def test_rule_max_only_errors_on_max(login, club_admin, club):
    """Max only (no min) shows error on max field."""
    c = login(club_admin)
    container = make_container(club, "Container")
    post = container_form_data(
        # min blank
        coins_max_pp="0",
        coins_max_gp="50",
        coins_max_sp="0",
        coins_max_cp="0",
    )
    r = c.post(url("edit", club, container.pk), post)
    assert r.status_code == 200
    form = r.context["form"]
    assert b"A coin range needs both a min and a max amount" in r.content
    assert "coins_min" in form.errors
    assert "A coin range needs both a min and a max amount" in str(form.errors["coins_min"])
    assert not form.non_field_errors()


def test_rule_max_lt_min_errors_on_max(login, club_admin, club):
    """Max < min shows error on max field."""
    c = login(club_admin)
    container = make_container(club, "Container")
    post = container_form_data(
        coins_min_pp="0",
        coins_min_gp="50",
        coins_min_sp="0",
        coins_min_cp="0",
        coins_max_pp="0",
        coins_max_gp="5",
        coins_max_sp="0",
        coins_max_cp="0",
    )
    r = c.post(url("edit", club, container.pk), post)
    assert r.status_code == 200
    form = r.context["form"]
    assert b"The maximum coin amount must be at least the minimum" in r.content
    assert "coins_max" in form.errors
    assert "The maximum coin amount must be at least the minimum" in str(form.errors["coins_max"])
    assert not form.non_field_errors()


def test_rule_max_zero_errors_on_max(login, club_admin, club):
    """Max = 0 shows error on max field."""
    c = login(club_admin)
    container = make_container(club, "Container")
    post = container_form_data(
        coins_min_pp="0",
        coins_min_gp="0",
        coins_min_sp="0",
        coins_min_cp="0",
        coins_max_pp="0",
        coins_max_gp="0",
        coins_max_sp="0",
        coins_max_cp="0",
    )
    r = c.post(url("edit", club, container.pk), post)
    assert r.status_code == 200
    form = r.context["form"]
    assert b"The maximum coin amount must be at least 1" in r.content
    assert "coins_max" in form.errors
    assert "The maximum coin amount must be at least 1" in str(form.errors["coins_max"])
    assert not form.non_field_errors()


def test_rule_step_no_range_errors_on_round(login, club_admin, club):
    """Step with no range shows error on round field."""
    c = login(club_admin)
    container = make_container(club, "Container")
    post = container_form_data(
        # No min/max
        coins_round_pp="0",
        coins_round_gp="25",
        coins_round_sp="0",
        coins_round_cp="0",
    )
    r = c.post(url("edit", club, container.pk), post)
    assert r.status_code == 200
    form = r.context["form"]
    assert b"A round-to step needs both a min and a max coin amount" in r.content
    assert "coins_round" in form.errors
    assert "A round-to step needs both a min and a max coin amount" in str(
        form.errors["coins_round"]
    )
    assert not form.non_field_errors()


def test_rule_step_no_multiple_errors_on_round(login, club_admin, club):
    """Step with no multiple inside range shows error on round field."""
    c = login(club_admin)
    container = make_container(club, "Container")
    post = container_form_data(
        coins_min_pp="0",
        coins_min_gp="1",
        coins_min_sp="0",
        coins_min_cp="0",
        coins_max_pp="0",
        coins_max_gp="2",
        coins_max_sp="0",
        coins_max_cp="0",
        coins_round_pp="0",
        coins_round_gp="5",
        coins_round_sp="0",
        coins_round_cp="0",
    )
    r = c.post(url("edit", club, container.pk), post)
    assert r.status_code == 200
    form = r.context["form"]
    assert b"The round-to step has no multiple inside the coin range" in r.content
    assert "coins_round" in form.errors
    assert "The round-to step has no multiple inside the coin range" in str(
        form.errors["coins_round"]
    )
    assert not form.non_field_errors()


def test_rule_step_zero_errors_on_round(login, club_admin, club):
    """Step = 0 shows error on round field."""
    c = login(club_admin)
    container = make_container(club, "Container")
    post = container_form_data(
        coins_min_pp="0",
        coins_min_gp="5",
        coins_min_sp="0",
        coins_min_cp="0",
        coins_max_pp="0",
        coins_max_gp="50",
        coins_max_sp="0",
        coins_max_cp="0",
        coins_round_pp="0",
        coins_round_gp="0",
        coins_round_sp="0",
        coins_round_cp="0",
    )
    r = c.post(url("edit", club, container.pk), post)
    assert r.status_code == 200
    form = r.context["form"]
    assert b"The round-to step must be at least 1" in r.content
    assert "coins_round" in form.errors
    assert "The round-to step must be at least 1" in str(form.errors["coins_round"])
    assert not form.non_field_errors()


# ---------------------------------------------------------------------------
# Toggle off clears range
# ---------------------------------------------------------------------------


def test_untick_container_box_clears_range(login, club_admin, club):
    """Untick the box on a container with a range and slots:
    range cleared to None, slot rows still in DB."""
    c = login(club_admin)
    container = make_coin_bag(club, "Container", min_cp=500, max_cp=5000, round_cp=2500)
    from items.tests.factories import add_slot

    item = Item.objects.create(club=club, name="Item", value_cp=1)
    add_slot(container, [(item, 1, 1, 1)], position=0)

    # POST without is_container (toggled off)
    post = form(
        name="Container",
        **{
            "slots-TOTAL_FORMS": "1",
            "slots-INITIAL_FORMS": "1",
            "slots-0-id": str(container.slots.first().pk),
            "slots-0-chance_pct": "100",
            "slots-0-unknown": "",
            "slots-0-position": "0",
            "slots-0-opts-TOTAL_FORMS": "1",
            "slots-0-opts-INITIAL_FORMS": "1",
            "slots-0-opts-0-id": str(container.slots.first().options.first().pk),
            "slots-0-opts-0-item": str(item.pk),
            "slots-0-opts-0-qty_min": "1",
            "slots-0-opts-0-qty_max": "1",
            "slots-0-opts-0-weight": "1",
        },
    )
    r = c.post(url("edit", club, container.pk), post)
    assert r.status_code == 302

    container.refresh_from_db()
    assert container.is_container is False
    assert container.coins_min_cp is None
    assert container.coins_max_cp is None
    assert container.coins_round_cp is None
    # Slots still exist but are inert
    assert container.slots.count() == 1
    assert container.slots.first().options.count() == 1


def test_post_range_with_box_off_on_plain_item(login, club_admin, club):
    """Posting a range with the box off on a plain item: saves with None."""
    c = login(club_admin)
    item = Item.objects.create(club=club, name="Plain Item", value_cp=100)
    post = form(
        name="Plain Item",
        coins_min_pp="0",
        coins_min_gp="5",
        coins_min_sp="0",
        coins_min_cp="0",
        coins_max_pp="0",
        coins_max_gp="50",
        coins_max_sp="0",
        coins_max_cp="0",
    )
    r = c.post(url("edit", club, item.pk), post)
    assert r.status_code == 302
    item.refresh_from_db()
    assert item.is_container is False
    assert item.coins_min_cp is None
    assert item.coins_max_cp is None
    assert item.coins_round_cp is None


# ---------------------------------------------------------------------------
# Stacked + container still refused
# ---------------------------------------------------------------------------


def test_stacked_container_with_range_refused(login, club_admin, club):
    """Stacked + container with a range is still refused."""
    c = login(club_admin)
    item = Item.objects.create(
        club=club,
        name="Stacked Container",
        is_stacked=True,
        unit_name="sheet",
        value_cp=100,
        value_units=10,
    )
    post = form(
        is_container="on",
        is_stacked="on",
        name="Stacked Container",
        unit_name="sheet",
        value_units="10",
        **{
            "slots-TOTAL_FORMS": "0",
            "slots-INITIAL_FORMS": "0",
        },
    )
    r = c.post(url("edit", club, item.pk), post)
    assert r.status_code == 200
    assert b"An item is a container or stacked, never both" in r.content


# ---------------------------------------------------------------------------
# Admin tests
# ---------------------------------------------------------------------------


def test_admin_change_page_shows_coin_fields(login, site_admin, club):
    """Admin change page shows the three coin fields."""
    from django.test import Client

    client = Client()
    client.force_login(site_admin)
    container = make_container(club, "Container")
    url = reverse("admin:items_item_change", args=[container.pk])
    r = client.get(url)
    assert r.status_code == 200
    assert b"coins_min_cp" in r.content
    assert b"coins_max_cp" in r.content
    assert b"coins_round_cp" in r.content


def test_admin_save_valid_range_on_container(login, site_admin, club):
    """Admin: valid range on a container saves."""
    from django.test import Client

    client = Client()
    client.force_login(site_admin)
    container = make_container(club, "Container")
    url = reverse("admin:items_item_change", args=[container.pk])
    post = {
        "name": "Container",
        "symbol": "",
        "description": "",
        "traits": "",
        "details": "",
        "gm_details": "",
        "rarity": "",
        "magic_type": "",
        "value_cp": "0",
        "retired": "",
        "is_container": "on",
        "is_stacked": "",
        "unit_name": "",
        "value_units": "1",
        "weight_hundredth_lb": "",
        "weight_units": "1",
        "coins_min_cp": "500",
        "coins_max_cp": "5000",
        "coins_round_cp": "2500",
    }
    r = client.post(url, post)
    assert r.status_code == 302
    container.refresh_from_db()
    assert container.coins_min_cp == 500
    assert container.coins_max_cp == 5000
    assert container.coins_round_cp == 2500


def test_admin_range_on_non_container_errors(login, site_admin, club):
    """Admin: range on a non-container errors on the right field."""
    from django.test import Client

    client = Client()
    client.force_login(site_admin)
    item = Item.objects.create(club=club, name="Plain Item", value_cp=100)
    url = reverse("admin:items_item_change", args=[item.pk])
    post = {
        "name": "Plain Item",
        "symbol": "",
        "description": "",
        "traits": "",
        "details": "",
        "gm_details": "",
        "rarity": "",
        "magic_type": "",
        "value_cp": "100",
        "retired": "",
        "is_container": "",
        "is_stacked": "",
        "unit_name": "",
        "value_units": "1",
        "weight_hundredth_lb": "",
        "weight_units": "1",
        "coins_min_cp": "500",
        "coins_max_cp": "5000",
        "coins_round_cp": "2500",
    }
    r = client.post(url, post)
    assert r.status_code == 200
    admin_form = r.context["adminform"].form
    assert b"Only a container can have a coin range" in r.content
    assert "coins_max_cp" in admin_form.errors
    assert "Only a container can have a coin range" in str(admin_form.errors["coins_max_cp"])


def test_admin_max_lt_min_errors_on_max(login, site_admin, club):
    """Admin: max < min errors on max field."""
    from django.test import Client

    client = Client()
    client.force_login(site_admin)
    container = make_container(club, "Container")
    url = reverse("admin:items_item_change", args=[container.pk])
    post = {
        "name": "Container",
        "symbol": "",
        "description": "",
        "traits": "",
        "details": "",
        "gm_details": "",
        "rarity": "",
        "magic_type": "",
        "value_cp": "0",
        "retired": "",
        "is_container": "on",
        "is_stacked": "",
        "unit_name": "",
        "value_units": "1",
        "weight_hundredth_lb": "",
        "weight_units": "1",
        "coins_min_cp": "5000",
        "coins_max_cp": "500",
        "coins_round_cp": "",
    }
    r = client.post(url, post)
    assert r.status_code == 200
    admin_form = r.context["adminform"].form
    assert b"The maximum coin amount must be at least the minimum" in r.content
    assert "coins_max_cp" in admin_form.errors
    assert "The maximum coin amount must be at least the minimum" in str(
        admin_form.errors["coins_max_cp"]
    )


def test_admin_step_no_multiple_errors_on_round(login, site_admin, club):
    """Admin: step with no multiple inside range errors on round field."""
    from django.test import Client

    client = Client()
    client.force_login(site_admin)
    container = make_container(club, "Container")
    url = reverse("admin:items_item_change", args=[container.pk])
    post = {
        "name": "Container",
        "symbol": "",
        "description": "",
        "traits": "",
        "details": "",
        "gm_details": "",
        "rarity": "",
        "magic_type": "",
        "value_cp": "0",
        "retired": "",
        "is_container": "on",
        "is_stacked": "",
        "unit_name": "",
        "value_units": "1",
        "weight_hundredth_lb": "",
        "weight_units": "1",
        "coins_min_cp": "100",
        "coins_max_cp": "200",
        "coins_round_cp": "500",
    }
    r = client.post(url, post)
    assert r.status_code == 200
    admin_form = r.context["adminform"].form
    assert b"The round-to step has no multiple inside the coin range" in r.content
    assert "coins_round_cp" in admin_form.errors
    assert "The round-to step has no multiple inside the coin range" in str(
        admin_form.errors["coins_round_cp"]
    )


# ---------------------------------------------------------------------------
# Re-render shows pp/gp/sp/cp
# ---------------------------------------------------------------------------


def test_rerender_shows_coins_in_pp_gp_sp_cp(login, club_admin, club):
    """After save, re-render shows values in pp/gp/sp/cp."""
    c = login(club_admin)
    container = make_container(club, "Container")
    post = container_form_data(
        coins_min_pp="0",
        coins_min_gp="5",
        coins_min_sp="0",
        coins_min_cp="0",
        coins_max_pp="0",
        coins_max_gp="50",
        coins_max_sp="0",
        coins_max_cp="0",
        coins_round_pp="0",
        coins_round_gp="25",
        coins_round_sp="0",
        coins_round_cp="0",
    )
    r = c.post(url("edit", club, container.pk), post)
    assert r.status_code == 302

    # GET the edit page again
    r = c.get(url("edit", club, container.pk))
    assert r.status_code == 200
    # Check that the form shows the values in the correct fields
    # The CoinsField widget should decompress to pp, gp, sp, cp
    assert b'name="coins_min_gp"' in r.content
    assert b'value="5"' in r.content  # 5 gp for min
    assert b'value="50"' in r.content  # 50 gp for max
    assert b'value="25"' in r.content  # 25 gp for round
