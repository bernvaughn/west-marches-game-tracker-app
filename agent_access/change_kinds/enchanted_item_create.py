"""Stub change kind: new enchanted item. A later slice fills this in."""

from . import register
from .base import ChangeInvalid, ChangeKind, DiffRow

KIND_KEY = "enchanted_item_create"
LABEL = "New enchanted item"
NOT_BUILT = f"{LABEL} is not built yet."


def validate(club, raw: dict) -> dict:
    raise ChangeInvalid(NOT_BUILT)


def snapshot(club, cleaned: dict) -> dict:
    raise ChangeInvalid(NOT_BUILT)


def apply(change, actor):
    raise ChangeInvalid(NOT_BUILT)


def undo(change, actor) -> None:
    raise ChangeInvalid(NOT_BUILT)


def diff(change) -> list[DiffRow]:
    return []


kind = ChangeKind(
    key=KIND_KEY,
    label=LABEL,
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

register(kind)
