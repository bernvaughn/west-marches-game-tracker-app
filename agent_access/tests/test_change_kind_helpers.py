"""Unit tests for the shared validation helpers in change_kinds/base.py."""

import pytest

from agent_access.change_kinds.base import (
    ChangeInvalid,
    fail,
    is_whole,
    note_unknown,
    reject_unknown,
    yes_no,
)

pytestmark = pytest.mark.story("A24")


@pytest.mark.parametrize("value", [0, 5, -3])
def test_is_whole_accepts_ints(value):
    assert is_whole(value) is True


@pytest.mark.parametrize("value", [True, False, 1.5, "3", None])
def test_is_whole_rejects_non_ints_and_bools(value):
    assert is_whole(value) is False


@pytest.mark.parametrize("value", [True, 1])
def test_yes_no_yes(value):
    assert yes_no(value) == "Yes"


@pytest.mark.parametrize("value", [False, None, 0])
def test_yes_no_no(value):
    assert yes_no(value) == "No"


def test_fail_raises_first_message_with_errors():
    errors = {"name": "Name is required.", "level": "Bad level."}
    with pytest.raises(ChangeInvalid) as caught:
        fail(errors)
    assert str(caught.value) == "Name is required."
    assert caught.value.errors == errors


def test_note_unknown_sets_sorted_message():
    errors = {}
    note_unknown({"b": 1, "a": 2, "ok": 3}, {"ok"}, errors)
    assert errors == {"unknown": "Unknown fields: a, b"}


def test_note_unknown_leaves_errors_empty_when_clean():
    errors = {}
    note_unknown({"ok": 1}, ["ok", "also"], errors)
    assert errors == {}


def test_reject_unknown_raises_without_errors():
    with pytest.raises(ChangeInvalid) as caught:
        reject_unknown({"b": 1, "a": 2, "ok": 3}, {"ok"})
    assert str(caught.value) == "Unknown fields: a, b"
    assert not caught.value.errors


def test_reject_unknown_returns_none_when_clean():
    assert reject_unknown({"ok": 1}, ["ok"]) is None
