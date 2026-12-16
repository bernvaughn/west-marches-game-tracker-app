"""Tag change kinds (A90): create a tag, retire a tag, delete an unused tag."""

from django.db.models import Q

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow

KIND_CREATE = "tag_create"
KIND_RETIRE = "tag_retire"
KIND_DELETE = "tag_delete"
MAX_TAG_NAME = 40

# Payload keys that name tags in other pending proposals.
_TAG_LIST_KEYS = (
    "tags",
    "tags_added",
    "tags_removed",
    "require_all",
    "require_any",
    "require_none",
    "departments",
)
_TAG_STRING_KEYS = ("tag",)
_ENCHANTMENT_TAG_FIELDS = (
    "tags_added",
    "tags_removed",
    "require_all",
    "require_any",
    "require_none",
)


def _only_name(raw) -> str:
    if not isinstance(raw, dict):
        raise ChangeInvalid("payload must be an object")
    unknown = set(raw) - {"name"}
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")
    name = raw.get("name")
    if not isinstance(name, str) or not name.strip():
        msg = "Name is required."
        raise ChangeInvalid(msg, errors={"name": msg})
    return name.strip()


def find_tag(club, name, *, lock=False):
    """Return the club's tag with this name, ignoring case, or None."""
    from items.models import ItemTag

    qs = ItemTag.objects.for_club(club)
    if lock:
        qs = qs.select_for_update()
    return qs.filter(name__iexact=(name or "").strip()).first()


def _existing(club, name):
    tag = find_tag(club, name)
    if tag is None:
        msg = f'There is no tag named "{name}".'
        raise ChangeInvalid(msg, errors={"name": msg})
    return tag


def _collect_names(value, names: set[str]) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if key in _TAG_LIST_KEYS and isinstance(item, list):
                names.update(s.strip().casefold() for s in item if isinstance(s, str))
            elif key in _TAG_STRING_KEYS and isinstance(item, str):
                names.add(item.strip().casefold())
            _collect_names(item, names)
    elif isinstance(value, list):
        for item in value:
            _collect_names(item, names)


def referenced_tag_names(kind: str, payload) -> set[str]:
    """Casefolded tag names a change payload uses. A tag_create names its own tag elsewhere."""
    if kind in (KIND_CREATE, KIND_RETIRE, KIND_DELETE):
        return set()
    names: set[str] = set()
    _collect_names(payload, names)
    names.discard("")
    return names


def pending_naming(club, tag, exclude=None) -> bool:
    """True when another pending proposal in the club names this tag."""
    from ..models import ProposedChange

    qs = (
        ProposedChange.objects.for_club(club)
        .filter(status=ProposedChange.Status.PENDING)
        .exclude(kind__in=("bundle", KIND_DELETE))
    )
    if exclude is not None:
        qs = qs.exclude(pk=exclude.pk)
    wanted = tag.name.casefold()
    for other in qs:
        if other.kind == KIND_RETIRE:
            for payload in (other.payload, other.edited_payload):
                name = (payload or {}).get("name")
                if isinstance(name, str) and name.strip().casefold() == wanted:
                    return True
            continue
        names: set[str] = set()
        _collect_names(other.payload, names)
        _collect_names(other.edited_payload, names)
        if wanted in names:
            return True
    return False


def use_summary(tag) -> list[str]:
    """Plain phrases for each kind of database row that uses the tag."""
    from items.models import ItemTag

    parts = []
    for rel in ItemTag._meta.related_objects:
        count = rel.related_model._default_manager.filter(**{rel.field.name: tag}).count()
        if count:
            model = rel.related_model._meta.verbose_name_plural
            parts.append(f"{count} {model} ({rel.field.name})")
    return parts


def _refuse_if_gated(tag) -> None:
    from items.services import _gate_choices_for_tag, _gate_refusal_message

    if _gate_choices_for_tag(tag).exists():
        msg = _gate_refusal_message(tag, "tag")
        raise ChangeInvalid(msg, errors={"name": msg})


def _refuse_if_used(club, tag, exclude=None) -> None:
    _refuse_if_gated(tag)
    parts = use_summary(tag)
    if pending_naming(club, tag, exclude):
        parts.append("another pending proposal")
    if parts:
        msg = f'Cannot delete "{tag.name}": it is used by {", ".join(parts)}.'
        raise ChangeInvalid(msg, errors={"name": msg})


def _keep_counts(tag) -> dict:
    from items.models import Enchantment, Item
    from shops.models import ShopBuyTagEntry, ShopDepartment

    enchant_q = Q()
    for field in _ENCHANTMENT_TAG_FIELDS:
        enchant_q |= Q(**{field: tag})
    return {
        "items": Item.objects.filter(tags=tag).count(),
        "enchantments": Enchantment.objects.filter(enchant_q).distinct().count(),
        "departments": ShopDepartment.objects.filter(tag=tag).count(),
        "buy_entries": ShopBuyTagEntry.objects.filter(tag=tag).count(),
    }


def _tag_state(tag) -> dict:
    return {"id": tag.pk, "name": tag.name, "color": tag.color, "retired": tag.retired}


# --- create ---


def validate_create(club, raw: dict) -> dict:
    name = _only_name(raw).lower()
    if len(name) > MAX_TAG_NAME:
        msg = f"Name must be at most {MAX_TAG_NAME} characters."
        raise ChangeInvalid(msg, errors={"name": msg})
    if find_tag(club, name) is not None:
        msg = f'A tag named "{name}" already exists.'
        raise ChangeInvalid(msg, errors={"name": msg})
    return {"name": name}


def snapshot_create(club, cleaned: dict) -> dict:
    return {}


def apply_create(change, actor):
    from items.models import ItemTag

    name = validate_create(change.club, change.effective_payload)["name"]
    tag = ItemTag.objects.create(club=change.club, name=name)
    change.applied = {"tag_id": tag.pk, "name": tag.name}
    change.target = tag
    return tag


def undo_create(change, actor) -> None:
    from items.models import ItemTag

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")
    tag = (
        ItemTag.objects.for_club(change.club)
        .select_for_update()
        .filter(pk=(change.applied or {}).get("tag_id"))
        .first()
    )
    if tag is None:
        raise ChangeNotUndoable("The tag no longer exists")
    if use_summary(tag):
        raise ChangeNotUndoable("The tag is in use now, so it cannot be removed")
    tag.delete()


def diff_create(change) -> list[DiffRow]:
    return [DiffRow("Tag", "—", change.effective_payload.get("name", ""))]


# --- retire ---


def validate_retire(club, raw: dict) -> dict:
    tag = _existing(club, _only_name(raw))
    if tag.retired:
        msg = f'"{tag.name}" is already retired.'
        raise ChangeInvalid(msg, errors={"name": msg})
    _refuse_if_gated(tag)
    return {"name": tag.name}


def snapshot_retire(club, cleaned: dict) -> dict:
    tag = find_tag(club, cleaned["name"])
    return {"tag_id": tag.pk, **_keep_counts(tag)}


def apply_retire(change, actor):
    tag = find_tag(change.club, change.effective_payload.get("name"), lock=True)
    if tag is None:
        raise ChangeInvalid("The tag no longer exists.")
    if tag.retired:
        raise ChangeInvalid(f'"{tag.name}" is already retired.')
    _refuse_if_gated(tag)
    tag.retired = True
    tag.save(update_fields=["retired"])
    change.applied = {"tag_id": tag.pk, "name": tag.name}
    change.target = tag
    return tag


def undo_retire(change, actor) -> None:
    from items.models import ItemTag

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")
    tag = (
        ItemTag.objects.for_club(change.club)
        .select_for_update()
        .filter(pk=(change.applied or {}).get("tag_id"))
        .first()
    )
    if tag is None:
        raise ChangeNotUndoable("The tag no longer exists")
    tag.retired = False
    tag.save(update_fields=["retired"])


def diff_retire(change) -> list[DiffRow]:
    before = change.before or {}
    name = change.effective_payload.get("name", "")
    return [
        DiffRow("Tag", name, f"{name} (retired)"),
        DiffRow("Items that keep it", "—", str(before.get("items", 0))),
        DiffRow("Enchantment rules that keep it", "—", str(before.get("enchantments", 0))),
        DiffRow("Shop departments that keep it", "—", str(before.get("departments", 0))),
        DiffRow("Shop buy list entries that keep it", "—", str(before.get("buy_entries", 0))),
    ]


# --- delete ---


def validate_delete(club, raw: dict) -> dict:
    tag = _existing(club, _only_name(raw))
    _refuse_if_used(club, tag)
    return {"name": tag.name}


def snapshot_delete(club, cleaned: dict) -> dict:
    return _tag_state(find_tag(club, cleaned["name"]))


def apply_delete(change, actor):
    tag = find_tag(change.club, change.effective_payload.get("name"), lock=True)
    if tag is None:
        raise ChangeInvalid("The tag no longer exists.")
    _refuse_if_used(change.club, tag, exclude=change)
    state = _tag_state(tag)
    tag.delete()
    change.applied = state
    return None


def undo_delete(change, actor) -> None:
    from items.models import ItemTag

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")
    applied = change.applied or {}
    if find_tag(change.club, applied.get("name")) is not None:
        raise ChangeNotUndoable("A tag with this name exists again")
    ItemTag.objects.create(
        club=change.club,
        name=applied["name"],
        color=applied.get("color", ""),
        retired=applied.get("retired", False),
    )


def diff_delete(change) -> list[DiffRow]:
    name = change.effective_payload.get("name", "")
    return [
        DiffRow("Tag", name, "— (deleted)"),
        DiffRow("Used by", "nothing (checked again when you approve)", "—"),
    ]


register(
    ChangeKind(
        key=KIND_CREATE,
        label="Create tag",
        validate=validate_create,
        snapshot=snapshot_create,
        apply=apply_create,
        undo=undo_create,
        diff=diff_create,
    )
)
register(
    ChangeKind(
        key=KIND_RETIRE,
        label="Retire tag",
        validate=validate_retire,
        snapshot=snapshot_retire,
        apply=apply_retire,
        undo=undo_retire,
        diff=diff_retire,
        club_admin_only=True,
    )
)
register(
    ChangeKind(
        key=KIND_DELETE,
        label="Delete tag",
        validate=validate_delete,
        snapshot=snapshot_delete,
        apply=apply_delete,
        undo=undo_delete,
        diff=diff_delete,
        club_admin_only=True,
    )
)
