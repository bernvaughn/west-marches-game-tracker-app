"""Retire an item with a replacement (U711, A99).

Every copy of the old item becomes the replacement, one for one, with no coin
change. There are no per-copy rows: a character holds what its ledger lines
sum to, so a swap is one ``adjustment`` entry per holder. The other places that
name the item (stalls, shop stock, wish lists, ...) are listed once in
``REFERENCES`` and follow the replacement. Nothing here deletes an ``Item``.

Query cost is constant: one aggregate for holders, ``bulk_create`` for entries,
lines and notices, and a fixed number of queries per reference model.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from django.db import transaction
from django.db.models import Sum

from accounts.plan_limits import LimitReached
from play_sessions.core import club_today

from . import enchanting
from .models import Enchantment, Item
from .values import format_item_value

NOTE_LIMIT = 1000


class ReplacementError(Exception):
    """A replacement is refused. The message is user-facing."""


@dataclass(frozen=True)
class ReplacementSpec:
    """The replacement: an existing ``item``, or ``base`` plus ``enchantment`` plus ``choice``."""

    item: Item | None = None
    base: Item | None = None
    enchantment: Enchantment | None = None
    choice: str = ""


# --- the table of places -------------------------------------------------------------------


@dataclass(frozen=True)
class Ref:
    """One model with a foreign key to ``Item`` that follows the replacement.

    ``flt`` selects the open rows. ``key`` lists the attributes that, with the
    item, form the unique key; ``None`` means the model has no unique key.
    ``clash`` says what happens when the replacement already has a row at the
    same key: ``drop`` removes the old row, ``add`` adds quantities, ``stock``
    adds quantities and lets a blank (unlimited) quantity win, ``note`` appends
    the old text. ``track`` marks the player detail rows that swap back.
    """

    label: str
    model_path: str
    flt: dict = field(default_factory=dict)
    exclude: dict = field(default_factory=dict)
    key: tuple = ()
    clash: str = ""
    track: bool = False
    item_field: str = "item"

    @property
    def model(self):
        from django.apps import apps

        return apps.get_model(self.model_path)

    def rows(self, item):
        qs = self.model.objects.filter(**{self.item_field: item}, **self.flt)
        return qs.exclude(**self.exclude) if self.exclude else qs


REFERENCES = (
    Ref("Possible contents of containers", "items.ContainerSlotOption"),
    Ref(
        "Player stalls",
        "player_characters.JunkMark",
        key=("character_id",),
        clash="add",
        track=True,
    ),
    Ref(
        "Shop stock",
        "shops.ShopStock",
        key=("shop_id", "bundle_units"),
        clash="stock",
    ),
    Ref("Shop buy lists", "shops.ShopBuyEntry", key=("shop_id",), clash="drop"),
    Ref(
        "Player notes",
        "player_characters.ItemNote",
        key=("character_id",),
        clash="note",
        track=True,
    ),
    Ref(
        "Favorites",
        "player_characters.FavoriteItem",
        key=("character_id",),
        clash="drop",
        track=True,
    ),
    Ref("Wish lists", "wishlist.WishlistEntry", key=("character_id",), clash="drop"),
    Ref("Loot parcels", "ledger.LootParcelLine", key=("parcel_id",), clash="add"),
    Ref("Class starting equipment", "starting_equipment.StartingEquipmentClassLine"),
    Ref("Background starting equipment", "starting_equipment.StartingEquipmentBackgroundLine"),
    Ref(
        "Magic starting options",
        "starting_equipment.MagicItemStartingOption",
        key=("template_id",),
        clash="drop",
    ),
    Ref(
        "Starting coin bags",
        "starting_equipment.StartingEquipmentLevelCoins",
        item_field="coin_bag",
    ),
    Ref("Magic starting slots", "starting_equipment.MagicStartingSlot", flt={"state": "requested"}),
    Ref(
        "Pending starting equipment requests",
        "starting_equipment.StartingEquipmentRequest",
        flt={"status": "pending"},
    ),
    Ref(
        "Open reward requests",
        "rewards.RewardRequestLine",
        flt={"request__decided_at__isnull": True},
    ),
    Ref("Quest requirements", "quests.QuestRequirement"),
    Ref("Quest rewards", "quests.QuestReward"),
    Ref("Downtime rewards", "downtime.DowntimeEntryItem"),
    Ref(
        "Club goals",
        "goals.GoalItemNeed",
        exclude={"goal__status": "finished"},
        key=("goal_id",),
        clash="add",
    ),
    Ref("Items that leave it behind", "items.Item", item_field="leaves_behind"),
)

REF_BY_MODEL = {ref.model_path.split(".")[1]: ref for ref in REFERENCES}


# --- checks --------------------------------------------------------------------------------


def _generated_check(club, spec):
    """Check an enchanted spec without writing; return ``(existing or None, fields, choice)``."""
    base, enchantment = spec.base, spec.enchantment
    if base is None or enchantment is None:
        raise ReplacementError("Pick an item, or a base item and an enchantment.")
    if base.club_id != club.pk or enchantment.club_id != club.pk:
        raise ReplacementError("The replacement belongs to another club.")
    if base.retired:
        raise ReplacementError(f'"{base.name}" is retired, so it cannot be the replacement base.')
    if enchantment.retired:
        raise ReplacementError(
            f'"{enchantment.name_pattern}" is retired, so it cannot make the replacement.'
        )
    choice = (spec.choice or "").strip()
    choices = enchantment.choices or []
    if choices:
        if not choice:
            label = enchantment.choice_label or "choice"
            raise ReplacementError(
                f"{enchantment.name_pattern} needs a {label}: one of {', '.join(choices)}."
            )
        canonical = next((c for c in choices if c.lower() == choice.lower()), None)
        if canonical is None:
            raise ReplacementError(
                f"{choice!r} is not a valid choice for {enchantment.name_pattern}; "
                f"pick one of: {', '.join(choices)}."
            )
        choice = canonical
    elif choice:
        raise ReplacementError(f"{enchantment.name_pattern} has no choices.")
    reasons = enchanting.eligible_for(base, enchantment)
    if reasons:
        raise ReplacementError(" ".join(reasons))
    existing = Item.objects.filter(
        base_item=base, enchantment=enchantment, enchantment_choice=choice
    ).first()
    fields = enchanting.generated_fields(base, enchantment, choice)
    if existing is None:
        name = fields["name"]
        if Item.objects.filter(club=club, name__iexact=name).exists():
            raise ReplacementError(
                f'"{name}" already exists as an item in this club; '
                "change the enchantment's name pattern."
            )
    return existing, fields, choice


def _target(club, spec):
    """Return ``(existing item or None, candidate)``; ``candidate`` is saved or unsaved."""
    if spec.item is not None:
        return spec.item, spec.item
    existing, fields, _choice = _generated_check(club, spec)
    return existing, existing or Item(**fields)


def _leaves_behind_old(new, old):
    """True when ``new`` leaves behind ``old``, directly or down the chain."""
    seen = set()
    current = new.leaves_behind if new.leaves_behind_id else None
    while current is not None and current.pk not in seen:
        if current.pk == old.pk:
            return True
        seen.add(current.pk)
        current = current.leaves_behind if current.leaves_behind_id else None
    return False


def _on_starting_equipment(club, old):
    from starting_equipment.models import (
        MagicItemStartingOption,
        StartingEquipmentBackgroundLine,
        StartingEquipmentClassLine,
        StartingEquipmentLevelCoins,
    )

    return (
        StartingEquipmentClassLine.objects.for_club(club).filter(item=old).exists()
        or StartingEquipmentBackgroundLine.objects.for_club(club).filter(item=old).exists()
        or MagicItemStartingOption.objects.for_club(club).filter(item=old).exists()
        or StartingEquipmentLevelCoins.objects.for_club(club).filter(coin_bag=old).exists()
    )


def check_replacement(club, old, spec):
    """Raise ``ReplacementError`` when ``old`` cannot be replaced by ``spec``. Writes nothing."""
    if old.club_id != club.pk:
        raise ReplacementError("The item belongs to another club.")
    if spec.item is not None and spec.item.club_id != club.pk:
        raise ReplacementError("The replacement belongs to another club.")
    if spec.item is not None and spec.item.pk == old.pk:
        raise ReplacementError("The replacement is the item you are retiring.")
    if spec.item is None and spec.base is not None and spec.base.pk == old.pk:
        raise ReplacementError("The replacement cannot be made from the item you are retiring.")
    if spec.item is not None and spec.item.retired:
        raise ReplacementError(f'"{spec.item.name}" is retired, so it cannot be the replacement.')
    existing, candidate = _target(club, spec)
    if existing is not None:
        if existing.pk == old.pk:
            raise ReplacementError("The replacement is the item you are retiring.")
        if existing.retired:
            raise ReplacementError(
                f'"{existing.name}" is retired, so it cannot be the replacement.'
            )
    if candidate.base_item_id == old.pk:
        raise ReplacementError(
            f'"{candidate.name}" is made from "{old.name}", so it cannot replace it.'
        )
    if candidate.is_stacked != old.is_stacked:
        raise ReplacementError(
            f'"{old.name}" and "{candidate.name}" count differently (one is stacked, '
            "one is not), so one copy cannot become one copy."
        )
    if candidate.is_container != old.is_container:
        raise ReplacementError(
            f'"{old.name}" and "{candidate.name}" differ in being a container, '
            "so copies cannot be swapped."
        )
    if _leaves_behind_old(candidate, old):
        raise ReplacementError(
            f'"{candidate.name}" leaves behind "{old.name}", so it cannot replace it.'
        )
    if candidate.no_starting_equipment and _on_starting_equipment(club, old):
        raise ReplacementError(
            f'"{old.name}" is starting equipment, but "{candidate.name}" is not allowed '
            "as starting equipment."
        )
    from .services import _gate_choices, _gate_refusal_message

    if _gate_choices(old).exists():
        raise ReplacementError(_gate_refusal_message(old, "item"))


# --- holders and places --------------------------------------------------------------------


def _holders(club, item):
    """``{character_id: quantity}`` for characters that hold ``item``. One query."""
    from ledger.models import LedgerLine

    rows = (
        LedgerLine.objects.filter(entry__club=club, item=item)
        .values("entry__character_id")
        .annotate(q=Sum("quantity"))
        .filter(q__gt=0)
        .order_by("entry__character_id")
    )
    return {r["entry__character_id"]: r["q"] for r in rows}


def _place_counts(club, old):
    places = []
    for ref in REFERENCES:
        count = ref.rows(old).count()
        if count:
            places.append({"label": ref.label, "count": count, "stays": False})
    from agent_access.models import ProposedBatch, ProposedLine

    pending = ProposedLine.objects.for_club(club).filter(
        item=old, batch__status=ProposedBatch.Status.PENDING
    )
    count = pending.count()
    if count:
        places.append({"label": "Pending agent batch lines (stay)", "count": count, "stays": True})
    return places


def replacement_preview(club, old, spec):
    """What a retire with ``spec`` would touch. Writes nothing. ``problems`` lists messages."""
    problems = []
    candidate = None
    try:
        check_replacement(club, old, spec)
    except ReplacementError as exc:
        problems.append(str(exc))
    try:
        _existing, candidate = _target(club, spec)
    except ReplacementError:
        candidate = spec.item
    holders = _holders(club, old)
    return {
        "old_name": old.name,
        "old_price": format_item_value(old),
        "replacement_name": candidate.name if candidate is not None else "",
        "new_price": format_item_value(candidate) if candidate is not None else "",
        "holders": len(holders),
        "copies": sum(holders.values()),
        "places": _place_counts(club, old),
        "problems": problems,
    }


# --- moving references ---------------------------------------------------------------------


def _merge(ref, old_row, new_row):
    """Fold ``old_row`` into ``new_row`` in memory; return the fields changed."""
    if ref.clash == "add":
        new_row.quantity += old_row.quantity
        return ["quantity"]
    if ref.clash == "stock":
        if old_row.quantity is None or new_row.quantity is None:
            new_row.quantity = None
        else:
            new_row.quantity += old_row.quantity
        return ["quantity"]
    if ref.clash == "note":
        new_row.text = f"{new_row.text}\n{old_row.text}"[:NOTE_LIMIT]
        return ["text"]
    return []


def _move_ref(ref, old, new):
    """Point the open rows of one model at ``new``; return ``(count, moved ids)``."""
    model = ref.model
    old_rows = list(ref.rows(old))
    if not old_rows:
        return 0, []
    clashes = {}
    if ref.key:
        first = ref.key[0]
        scope_ids = {getattr(r, first) for r in old_rows}
        existing = {
            tuple(getattr(r, k) for k in ref.key): r
            for r in model.objects.filter(
                **{ref.item_field: new, f"{first}__in": scope_ids},
            )
        }
        for row in old_rows:
            hit = existing.get(tuple(getattr(row, k) for k in ref.key))
            if hit is not None:
                clashes[row.pk] = (row, hit)
    if clashes:
        fields = set()
        for old_row, new_row in clashes.values():
            fields.update(_merge(ref, old_row, new_row))
        if fields:
            model.objects.bulk_update([n for _o, n in clashes.values()], sorted(fields))
        model.objects.filter(pk__in=list(clashes)).delete()
    moving = [r.pk for r in old_rows if r.pk not in clashes]
    if moving:
        model.objects.filter(pk__in=moving).update(**{ref.item_field: new})
    return len(old_rows), moving if ref.track else []


def _move_references(old, new):
    counts, moved = {}, {}
    for ref in REFERENCES:
        count, ids = _move_ref(ref, old, new)
        if count:
            counts[ref.label] = count
        if ref.track:
            moved[ref.model_path.split(".")[1]] = ids
    return counts, moved


# --- ledger and notices --------------------------------------------------------------------


def _write_entries(club, rows, kind, actor, via_agent, note):
    """Bulk write one entry per ``(character_id, minus_item, plus_item, qty, reverses_id)``.

    Returns the new entry ids in the order of ``rows``.
    """
    from ledger.models import LedgerEntry, LedgerLine

    today = club_today(club)
    entries = [
        LedgerEntry(
            club=club,
            date=today,
            character_id=character_id,
            kind=kind,
            note=note,
            created_by=actor,
            via_agent=via_agent,
            reverses_id=reverses_id,
        )
        for character_id, _minus, _plus, _qty, reverses_id in rows
    ]
    LedgerEntry.objects.bulk_create(entries)
    lines = []
    for entry, (_cid, minus, plus, qty, _rev) in zip(entries, rows, strict=True):
        lines.append(LedgerLine(entry=entry, item=minus, quantity=-qty, coins=0))
        lines.append(LedgerLine(entry=entry, item=plus, quantity=qty, coins=0))
    LedgerLine.objects.bulk_create(lines)
    return [e.pk for e in entries]


def _notify(club, character_ids, text_for):
    """One generic notice per owner membership. ``text_for(names)`` builds the text."""
    from player_characters.models import Character
    from player_items.models import PlayerNotice

    chars = list(Character.objects.filter(pk__in=character_ids).values("id", "owner_id", "name"))
    by_owner = defaultdict(list)
    for row in sorted(chars, key=lambda r: r["id"]):
        by_owner[row["owner_id"]].append(row)
    notices = []
    for owner_id, rows in by_owner.items():
        names = ", ".join(r["name"] for r in rows)
        notices.append(
            PlayerNotice(
                membership_id=owner_id,
                club=club,
                character_id=rows[0]["id"] if len(rows) == 1 else None,
                kind=PlayerNotice.Kind.GENERIC,
                text=text_for(names),
            )
        )
    PlayerNotice.objects.bulk_create(notices)
    return len(notices)


# --- the service ---------------------------------------------------------------------------


def retire_with_replacement(club, old, spec, actor, *, via_agent=False):
    """Retire ``old`` and swap every copy to the replacement, in one transaction.

    Returns a JSON-safe record that :func:`swap_back` reads.
    """
    with transaction.atomic():
        check_replacement(club, old, spec)
        created = False
        if spec.item is not None:
            new = spec.item
        else:
            existing, _fields, choice = _generated_check(club, spec)
            created = existing is None
            try:
                new = enchanting.get_or_create_generated_item(spec.base, spec.enchantment, choice)
            except (enchanting.EnchantingError, LimitReached) as exc:
                raise ReplacementError(str(exc)) from exc
        old.retired = True
        old.save(update_fields=["retired"])
        holders = _holders(club, old)
        note = f'Replaced "{old.name}" with "{new.name}" (the old item was retired).'
        rows = [(cid, old, new, qty, None) for cid, qty in holders.items()]
        entry_ids = _write_entries(club, rows, "adjustment", actor, via_agent, note)
        counts, moved = _move_references(old, new)
        if holders:
            _notify(
                club,
                list(holders),
                lambda names: f'Your "{old.name}" is now "{new.name}" in the catalogue ({names}).',
            )
        return {
            "replacement_id": new.pk,
            "replacement_created": created,
            "holders": [
                {"character_id": cid, "quantity": qty, "entry_id": eid}
                for (cid, qty), eid in zip(holders.items(), entry_ids, strict=True)
            ],
            "moved": moved,
            "counts": counts,
        }


def swap_back(club, old, new, record, actor, *, via_agent=False):
    """Swap copies back from ``new`` to ``old`` after an undo.

    Per holder, swaps back the smaller of what was swapped and what the
    character holds of ``new`` now; the rest is skipped (sold, given or used).
    """
    with transaction.atomic():
        now_held = _holders(club, new)
        rows, swapped_for = [], {}
        swapped_back = skipped = 0
        for holder in record.get("holders", []):
            cid, qty = holder["character_id"], holder["quantity"]
            back = min(qty, now_held.get(cid, 0))
            skipped += qty - back
            if back > 0:
                rows.append((cid, new, old, back, holder["entry_id"]))
                swapped_for[cid] = back
                swapped_back += back
        note = f'Swapped "{new.name}" back to "{old.name}" (the retire was undone).'
        if rows:
            _write_entries(club, rows, "reversal", actor, via_agent, note)
            _notify(
                club,
                list(swapped_for),
                lambda names: (
                    f'Your "{new.name}" is "{old.name}" again in the catalogue ({names}).'
                ),
            )
        _move_back(club, old, new, record.get("moved", {}))
        sentence = f"Swapped back {swapped_back} {'copy' if swapped_back == 1 else 'copies'}."
        if skipped:
            sentence = (
                f"Swapped back {swapped_back} of {swapped_back + skipped} copies; "
                f"{skipped} {'was' if skipped == 1 else 'were'} skipped because "
                "they were sold, given away or used since."
            )
        return {"swapped_back": swapped_back, "skipped": skipped, "note": sentence}


def _move_back(club, old, new, moved):
    """Move the recorded detail rows that still name ``new`` back to ``old``, unless they clash."""
    for model_name, ids in moved.items():
        if not ids:
            continue
        model = REF_BY_MODEL[model_name].model
        rows = list(model.objects.for_club(club).filter(pk__in=ids, item=new))
        taken = set(
            model.objects.filter(
                item=old, character_id__in=[r.character_id for r in rows]
            ).values_list("character_id", flat=True)
        )
        movable = [r.pk for r in rows if r.character_id not in taken]
        if movable:
            model.objects.filter(pk__in=movable).update(item=old)


__all__ = [
    "REFERENCES",
    "ReplacementError",
    "ReplacementSpec",
    "check_replacement",
    "replacement_preview",
    "retire_with_replacement",
    "swap_back",
]
