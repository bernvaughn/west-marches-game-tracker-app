"""Guard: a pop-up trigger must not inherit hx-select from a parent (U186)."""

import pytest

from core.tests.htmx_inheritance import modal_triggers_inheriting

pytestmark = pytest.mark.story("U186")

LINK = '<a data-app-modal aria-label="Details for X" hx-get="/x/"{extra}>i</a>'


def _page(parent_attrs, extra=""):
    return f"<div {parent_attrs}>{LINK.format(extra=extra)}</div>"


def test_parent_select_without_disinherit_is_fault():
    assert len(modal_triggers_inheriting(_page('hx-select=".b"'))) == 1


def test_disinherit_star_is_ok():
    assert modal_triggers_inheriting(_page('hx-select=".b" hx-disinherit="*"')) == []


def test_disinherit_swap_only_is_fault():
    assert modal_triggers_inheriting(_page('hx-select=".b" hx-disinherit="hx-swap"'))


def test_disinherit_listing_attrs_is_ok():
    html = _page('hx-select=".b" hx-select-oob="#c" hx-disinherit="hx-select hx-select-oob"')
    assert modal_triggers_inheriting(html) == []


def test_own_unset_is_ok():
    assert modal_triggers_inheriting(_page('hx-select=".b"', ' hx-select="unset"')) == []


def test_nearer_disinherit_star_shields_far_select():
    html = f'<div hx-select=".b"><ul hx-disinherit="*">{LINK.format(extra="")}</ul></div>'
    assert modal_triggers_inheriting(html) == []


def test_select_oob_alone_is_fault():
    assert modal_triggers_inheriting(_page('hx-select-oob="#c"'))
