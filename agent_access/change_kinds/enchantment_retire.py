"""The enchantment_retire change kind (A54): retire an enchantment."""

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow
from .enchantment import enchantment_state, stale_key
from .enchantment_update import STALE, affected_counts, find_enchantment

KIND_KEY = "enchantment_retire"
LABEL = "Retire enchantment"


def validate(club, raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise ChangeInvalid("payload must be an object")
    unknown = set(raw) - {"enchantment_id"}
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")
    enchantment = find_enchantment(club, raw.get("enchantment_id"))
    if enchantment.retired:
        msg = f'"{enchantment.name_pattern}" is already retired.'
        raise ChangeInvalid(msg, errors={"enchantment_id": msg})
    return {"enchantment_id": enchantment.pk}


def snapshot(club, cleaned: dict) -> dict:
    from items.models import Enchantment

    enchantment = Enchantment.objects.get(club=club, pk=cleaned["enchantment_id"])
    return {
        "enchantment_id": enchantment.pk,
        "state": enchantment_state(enchantment),
        **affected_counts(enchantment),
    }


def apply(change, actor):
    enchantment = find_enchantment(change.club, change.before.get("enchantment_id"), lock=True)
    if stale_key(enchantment_state(enchantment)) != stale_key(change.before["state"]):
        raise ChangeInvalid(STALE)
    enchantment.retired = True
    enchantment.save()
    change.applied = {"enchantment_id": enchantment.pk, "state": enchantment_state(enchantment)}
    change.target = enchantment
    return enchantment


def undo(change, actor) -> None:
    from items.models import Enchantment

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")
    applied = change.applied or {}
    enchantment = (
        Enchantment.objects.select_for_update()
        .filter(club=change.club, pk=applied.get("enchantment_id"))
        .first()
    )
    if enchantment is None:
        raise ChangeNotUndoable("The enchantment no longer exists")
    if stale_key(enchantment_state(enchantment)) != stale_key(applied["state"]):
        raise ChangeNotUndoable("The enchantment was edited after it was retired")
    enchantment.retired = False
    enchantment.save()


def diff(change) -> list[DiffRow]:
    before = change.before or {}
    return [
        DiffRow("Retired", "No", "Yes"),
        DiffRow(
            "Generated items retired", "—", f"{before.get('generated_items', 0)} (held items stay)"
        ),
        DiffRow(
            "Shop lines affected",
            "—",
            f"{before.get('shop_lines', 0)} (they stay; the site hides retired enchantments)",
        ),
    ]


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
