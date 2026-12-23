"""The blank inventory rows fill the last printed page on Letter and A4."""

import pytest

from play_tracker.printing import _blank_item_rows

pytestmark = pytest.mark.story("U1039")


def _items(count, name="Item", circles=0):
    return [{"name": name, "circles": range(circles)} for _ in range(count)]


@pytest.mark.parametrize(("count", "blank"), [(0, 24), (4, 20), (22, 3), (26, 3), (40, 15)])
def test_blank_rows_fill_last_page(count, blank):
    assert len(_blank_item_rows(_items(count), coins=("a",))) == blank


def test_long_name_counts_two_rows():
    assert len(_blank_item_rows(_items(1, name="x" * 70), coins=("a",))) == 22
