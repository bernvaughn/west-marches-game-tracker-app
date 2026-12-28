import pytest

from core.numbers import int_or

pytestmark = pytest.mark.story("U2344")


@pytest.mark.parametrize(
    ("value", "expected"),
    [("7", 7), (7, 7), (" 7 ", 7), ("-3", -3)],
)
def test_good_input(value, expected):
    assert int_or(value) == expected


@pytest.mark.parametrize("value", [None, "", "abc", "1.5"])
def test_bad_input_gives_none_by_default(value):
    assert int_or(value) is None


def test_custom_default_comes_back():
    assert int_or("abc", 9) == 9
    assert int_or(None, 0) == 0
