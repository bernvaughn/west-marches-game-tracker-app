"""Unit tests for the shared MCP propose-tool argument checks."""

import pytest

from agent_access.mcp._common import check_text_args, to_whole_number
from agent_access.mcp.server import ToolError

pytestmark = pytest.mark.story("A16")


@pytest.mark.parametrize("name", [None, "", "   "])
def test_name_required(name):
    with pytest.raises(ToolError, match=r"^name is required\.$"):
        check_text_args(name=name)


def test_name_is_stripped_and_returned():
    assert check_text_args(name="  Brew  ") == "Brew"


@pytest.mark.parametrize(
    ("field", "limit"),
    [("name", 200), ("description", 5000), ("note", 2000), ("idempotency_key", 200)],
)
def test_length_limits(field, limit):
    kwargs = {"name": "ok"}
    kwargs[field] = "x" * limit
    check_text_args(**kwargs)
    kwargs[field] = "x" * (limit + 1)
    with pytest.raises(ToolError) as err:
        check_text_args(**kwargs)
    assert str(err.value) == f"{field} must be at most {limit} characters."


def test_name_not_required_skips_name_checks():
    assert check_text_args(name_required=False) is None
    assert check_text_args(name=None, note="x", name_required=False) is None


def test_name_not_required_still_checks_given_name():
    with pytest.raises(ToolError, match="name must be at most 200 characters."):
        check_text_args(name="x" * 201, name_required=False)


def test_name_error_comes_first():
    with pytest.raises(ToolError, match="name is required."):
        check_text_args(name="", note="x" * 3000)


def test_to_whole_number():
    assert to_whole_number(None, "cost") is None
    assert to_whole_number("5", "cost") == 5
    assert to_whole_number(7, "cost") == 7
    for bad in ("x", [1]):
        with pytest.raises(ToolError) as err:
            to_whole_number(bad, "cost")
        assert str(err.value) == "cost must be a whole number."
