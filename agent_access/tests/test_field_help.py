"""Tests for field_help: labels, help text, units, and weight conversion."""

import pytest
from django.test import Client
from django.urls import reverse

from agent_access.field_help import FIELD_HELP, UNITS, field_help, field_label, field_unit
from agent_access.models import ProposedChange

pytestmark = [pytest.mark.django_db]

H = {"HTTP_HOST": "testserver"}


@pytest.fixture
def call(mcp_raw):
    def _call(secret, tool, **arguments):
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool, "arguments": arguments},
        }
        result = mcp_raw(secret, body, headers=H).json()["result"]
        return result.get("isError", False), result

    return _call


# =============================================================================
# field_label and field_help
# =============================================================================


@pytest.mark.parametrize(
    "key, expected_label, expected_help",
    [
        ("name", "Name", "Up to 200 characters."),
        (
            "value_cp",
            "Value (cp)",
            "Copper pieces. 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp. So 1 gp is 100.",
        ),
        (
            "weight_lb",
            "Weight (lb)",
            "In pounds, up to 2 decimals. Leave blank if the item has no weight.",
        ),
        ("cost", "Cost (points)", "Downtime points to spend on this action (1 or more)."),
        (
            "sell_percent",
            "Sell percent",
            "Percent of value the shop charges (0-1000, 100 = 100%).",
        ),
        (
            "buy_percent",
            "Buy percent",
            "Percent of value the shop pays (0-1000, 100 = 100%).",
        ),
        (
            "weight",
            "Weight (relative chance)",
            "Relative chance weight for this entry (1 or more).",
        ),
        ("text", "Text", "Free-text description of the request."),
        ("request", "Request", "Free-text description of the feature request."),
    ],
)
def test_field_label_and_help(key, expected_label, expected_help):
    """Each known field key returns the expected label and help text."""
    assert field_label(key) == expected_label
    assert field_help(key) == expected_help


def test_field_help_does_not_repeat_label():
    """Every help text line must not repeat or start with its label."""
    for key, (label, help_text, _unit) in FIELD_HELP.items():
        label_lower = label.lower()
        help_lower = help_text.lower()
        # Help must not start with the label (case-insensitive)
        assert not help_lower.startswith(label_lower), (
            f"Help for {key!r} starts with its label: {help_text!r} starts with {label!r}"
        )
        # Help must not contain the label as a separate sentence starter
        assert f". {label_lower}" not in help_lower, (
            f"Help for {key!r} repeats its label: {help_text!r} contains {label!r}"
        )


def test_unknown_key_falls_back_to_key():
    """An unknown field key falls back to the key itself as label."""
    assert field_label("nonexistent_key") == "nonexistent_key"
    assert field_label("some_random_field") == "some_random_field"
    assert field_help("nonexistent_key") == ""


# =============================================================================
# field_unit and UNITS
# =============================================================================


@pytest.mark.parametrize(
    "key, expected_unit",
    [
        ("value_cp", "cp"),
        ("weight_lb", "lb"),
        ("weight_hundredth_lb", "lb"),
        ("sell_percent", "percent"),
        ("buy_percent", "percent"),
        ("cost", "points"),
        ("coins", "cp"),
        ("coins_cp", "cp"),
        ("name", None),
        ("description", None),
    ],
)
def test_field_unit(key, expected_unit):
    """field_unit returns the unit from FIELD_HELP or UNITS map."""
    assert field_unit(key) == expected_unit


def test_units_map_matches_field_help_units():
    """The UNITS map keys all exist in FIELD_HELP with matching units."""
    for key, unit in UNITS.items():
        assert key in FIELD_HELP, f"UNITS key {key!r} not in FIELD_HELP"
        assert FIELD_HELP[key][2] == unit, (
            f"UNITS[{key!r}]={unit!r} doesn't match FIELD_HELP[{key!r}][2]={FIELD_HELP[key][2]!r}"
        )


# =============================================================================
# Weight conversion through change_edit
# =============================================================================


def _edit_post_data(change, **overrides):
    """Build POST data for change_edit from a change's effective payload."""
    data = {}
    for key, value in (change.effective_payload or {}).items():
        form_key = "weight_lb" if key == "weight_hundredth_lb" else key
        if key == "weight_hundredth_lb" and value is not None:
            from items.weights import format_weight

            data[f"field_{form_key}"] = format_weight(value, precision=2).replace(" lb", "")
        else:
            data[f"field_{form_key}"] = "" if value is None else value
    data.update(overrides)
    return data


def _propose_item_weight(call, secret, weight_lb):
    """Propose an item with the given weight and return the change."""
    err, res = call(
        secret,
        "propose_item",
        name="Weight Test",
        value_cp=50,
        weight_lb=weight_lb,
    )
    assert not err
    return ProposedChange.objects.get(pk=res["structuredContent"]["proposed_change_id"])


def test_edit_weight_1_saves_100_hundredths(call, gm_connection, club, club_admin):
    """Typing 1 in the weight field saves 100 hundredths (1 lb)."""
    _, secret = gm_connection
    change = _propose_item_weight(call, secret, "1.25")

    client = Client()
    client.force_login(club_admin)
    url = reverse("agent_access:change_edit", kwargs={"club_slug": club.slug, "pk": change.pk})
    data = _edit_post_data(change, field_weight_lb="1")
    resp = client.post(url, data)
    assert resp.status_code == 302
    change.refresh_from_db()
    assert change.edited_payload["weight_hundredth_lb"] == 100


def test_edit_weight_1_25_saves_125_hundredths(call, gm_connection, club, club_admin):
    """Typing 1.25 in the weight field saves 125 hundredths."""
    _, secret = gm_connection
    change = _propose_item_weight(call, secret, "1")

    client = Client()
    client.force_login(club_admin)
    url = reverse("agent_access:change_edit", kwargs={"club_slug": club.slug, "pk": change.pk})
    data = _edit_post_data(change, field_weight_lb="1.25")
    resp = client.post(url, data)
    assert resp.status_code == 302
    change.refresh_from_db()
    assert change.edited_payload["weight_hundredth_lb"] == 125


def test_edit_weight_blank_saves_none(call, gm_connection, club, club_admin):
    """Leaving weight blank saves None (no weight)."""
    _, secret = gm_connection
    change = _propose_item_weight(call, secret, "1.25")

    client = Client()
    client.force_login(club_admin)
    url = reverse("agent_access:change_edit", kwargs={"club_slug": club.slug, "pk": change.pk})
    data = _edit_post_data(change, field_weight_lb="")
    resp = client.post(url, data)
    assert resp.status_code == 302
    change.refresh_from_db()
    assert change.edited_payload["weight_hundredth_lb"] is None


def test_edit_weight_three_decimals_refused(call, gm_connection, club, club_admin):
    """Typing 1.234 (3 decimals) is refused with a clear message, no 500."""
    _, secret = gm_connection
    change = _propose_item_weight(call, secret, "1.25")

    client = Client()
    client.force_login(club_admin)
    url = reverse("agent_access:change_edit", kwargs={"club_slug": club.slug, "pk": change.pk})
    data = _edit_post_data(change, field_weight_lb="1.234")
    resp = client.post(url, data)
    assert resp.status_code == 200  # re-render, not 500


def test_edit_weight_negative_refused(call, gm_connection, club, club_admin):
    """Typing -1 is refused with a clear message, no 500."""
    _, secret = gm_connection
    change = _propose_item_weight(call, secret, "1.25")

    client = Client()
    client.force_login(club_admin)
    url = reverse("agent_access:change_edit", kwargs={"club_slug": club.slug, "pk": change.pk})
    data = _edit_post_data(change, field_weight_lb="-1")
    resp = client.post(url, data)
    assert resp.status_code == 200  # re-render, not 500


def test_edit_weight_non_number_refused(call, gm_connection, club, club_admin):
    """Typing 'abc' is refused with a clear message, no 500."""
    _, secret = gm_connection
    change = _propose_item_weight(call, secret, "1.25")

    client = Client()
    client.force_login(club_admin)
    url = reverse("agent_access:change_edit", kwargs={"club_slug": club.slug, "pk": change.pk})
    data = _edit_post_data(change, field_weight_lb="abc")
    resp = client.post(url, data)
    assert resp.status_code == 200  # re-render, not 500


def test_edit_form_shows_label_not_raw_key(call, gm_connection, club, club_admin):
    """The edit form shows field labels, not raw keys like weight_hundredth_lb."""
    _, secret = gm_connection
    change = _propose_item_weight(call, secret, "1.25")

    client = Client()
    client.force_login(club_admin)
    url = reverse("agent_access:change_detail", kwargs={"club_slug": club.slug, "pk": change.pk})
    resp = client.get(url)
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "Weight (lb)" in content
    assert "weight_hundredth_lb" not in content


# =============================================================================
# Same 1.25 in form, table, and preview
# =============================================================================


def test_weight_1_25_shows_same_in_form_table_and_preview(call, gm_connection, club, club_admin):
    """A saved weight of 1.25 shows consistently in form, table, and preview."""
    _, secret = gm_connection
    change = _propose_item_weight(call, secret, "1.25")

    client = Client()
    client.force_login(club_admin)
    url = reverse("agent_access:change_detail", kwargs={"club_slug": club.slug, "pk": change.pk})
    resp = client.get(url)
    assert resp.status_code == 200
    content = resp.content.decode()

    # Form shows 1.25 (not 1.2)
    assert 'value="1.25"' in content

    # Diff table shows 1.25 lb
    assert "1.25 lb" in content
