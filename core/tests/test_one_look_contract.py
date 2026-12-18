"""The shared pieces of the One look epic: or_dash, print_button, empty states."""

import pytest
from django.contrib.auth import get_user_model
from django.template import Context, Template
from django.template.loader import render_to_string

from core.templatetags.ui import or_dash
from core.ui import EMPTY_MARK


@pytest.mark.story("U642")
@pytest.mark.django_db
def test_or_dash_marks_empty_values_only():
    assert EMPTY_MARK == "—"
    for empty in (None, "", [], (), get_user_model().objects.none()):
        assert or_dash(empty) == EMPTY_MARK
    for kept in (0, 0.0, False, "Alice", [1]):
        assert or_dash(kept) == kept


@pytest.mark.story("U642")
def test_or_dash_filter_loads_in_a_template():
    out = Template("{% load ui %}{{ v|or_dash }}").render(Context({"v": ""}))
    assert out == EMPTY_MARK


@pytest.mark.story("U644")
def test_print_button_default_is_a_plain_print_button():
    html = render_to_string("components/print_button.html")
    assert 'type="button"' in html
    assert "data-wm-print" in html
    assert "btn-primary" in html and "wm-print-btn" in html
    assert "#printer" in html
    assert "Print" in html
    assert "Print cards" in render_to_string(
        "components/print_button.html", {"label": "Print cards"}
    )


@pytest.mark.story("U644")
def test_print_button_submit_mode():
    html = render_to_string("components/print_button.html", {"submit": True})
    assert 'type="submit"' in html
    assert "data-wm-print" not in html


@pytest.mark.story("U660")
def test_empty_state_compact_and_action_class():
    base = {"text": "Nothing.", "action_url": "/x/", "action_label": "Go"}
    plain = render_to_string("components/empty_state.html", base)
    assert "wm-empty--compact" not in plain
    assert "btn btn-primary" in plain
    compact = render_to_string(
        "components/empty_state.html",
        {**base, "compact": True, "action_class": "btn-outline-primary"},
    )
    assert "wm-empty wm-empty--compact" in compact
    assert "btn-outline-primary" in compact
    assert "btn-primary" not in compact


@pytest.mark.story("U660")
def test_data_table_empty_renders_the_panel():
    html = render_to_string("components/data_table_empty.html", {"cols": 4, "text": "No lines."})
    assert 'colspan="4"' in html
    assert "wm-empty wm-empty--compact" in html
    assert "#inbox" in html
    assert "No lines." in html
    assert "Nothing here yet." in render_to_string("components/data_table_empty.html", {"cols": 2})
    with_action = render_to_string(
        "components/data_table_empty.html",
        {"cols": 2, "action_url": "/a/", "action_label": "Add"},
    )
    assert 'class="btn btn-outline-primary" href="/a/"' in with_action
