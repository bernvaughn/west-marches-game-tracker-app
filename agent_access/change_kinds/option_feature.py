"""Stub change kinds for features of species, classes, subclasses and backgrounds."""

from . import register
from .base import ChangeInvalid, ChangeKind, DiffRow

KIND_CREATE = "option_feature_create"
LABEL_CREATE = "Add feature"
KIND_UPDATE = "option_feature_update"
LABEL_UPDATE = "Update feature"


def _not_built_create() -> ChangeInvalid:
    return ChangeInvalid(f"{LABEL_CREATE} is not built yet.")


def _not_built_update() -> ChangeInvalid:
    return ChangeInvalid(f"{LABEL_UPDATE} is not built yet.")


def validate_create(club, raw: dict) -> dict:
    raise _not_built_create()


def snapshot_create(club, cleaned: dict) -> dict:
    raise _not_built_create()


def apply_create(change, actor):
    raise _not_built_create()


def undo_create(change, actor) -> None:
    raise _not_built_create()


def diff_create(change) -> list[DiffRow]:
    return []


def validate_update(club, raw: dict) -> dict:
    raise _not_built_update()


def snapshot_update(club, cleaned: dict) -> dict:
    raise _not_built_update()


def apply_update(change, actor):
    raise _not_built_update()


def undo_update(change, actor) -> None:
    raise _not_built_update()


def diff_update(change) -> list[DiffRow]:
    return []


register(
    ChangeKind(
        key=KIND_CREATE,
        label=LABEL_CREATE,
        validate=validate_create,
        snapshot=snapshot_create,
        apply=apply_create,
        undo=undo_create,
        diff=diff_create,
        club_admin_only=True,
    )
)


register(
    ChangeKind(
        key=KIND_UPDATE,
        label=LABEL_UPDATE,
        validate=validate_update,
        snapshot=snapshot_update,
        apply=apply_update,
        undo=undo_update,
        diff=diff_update,
        club_admin_only=True,
    )
)
