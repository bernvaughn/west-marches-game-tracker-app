"""Agent tools: read spells and propose new spells and changes (A104)."""

from functools import partial
from typing import Any

from mcp.server.mcpserver import Context

from agent_access.mcp._common import check_text_args, serialize_change, submit_proposal
from agent_access.mcp.paging import paginate
from agent_access.mcp.server import ToolError, agent_tool
from character_options.editions import edition_q, parse_edition
from character_options.models import CharacterClass
from character_options.srd_credit import credits_for
from spells.models import SCHOOLS, Spell

_serialize_change = partial(serialize_change, before_applied=True, note_created=True)


def _submit(ctx, mcp_ctx, kind, values, note, idempotency_key):
    check_text_args(note=note, idempotency_key=idempotency_key, name_required=False)
    raw = {k: v for k, v in values.items() if v is not None}
    return submit_proposal(
        ctx, mcp_ctx, kind, "spell", raw, note, idempotency_key, _serialize_change, dedupe=None
    )


def _credit(credit) -> dict[str, str]:
    return {
        "label": credit.label,
        "text": credit.text,
        "source_url": credit.source_url,
        "license_url": credit.license_url,
    }


def _row(spell) -> dict[str, Any]:
    return {
        "spell_id": spell.pk,
        "name": spell.name,
        "level": spell.level,
        "school": spell.school,
        "casting_time": spell.casting_time,
        "range": spell.range,
        "verbal": spell.verbal,
        "somatic": spell.somatic,
        "material": spell.material,
        "duration": spell.duration,
        "concentration": spell.concentration,
        "ritual": spell.ritual,
        "classes": [
            {"class_id": c.pk, "name": c.name} for c in sorted(spell.classes.all(), key=_class_key)
        ],
        "attack": spell.attack,
        "save_ability": spell.save_ability,
        "damage_dice": spell.damage_dice,
        "damage_type": spell.damage_type,
        "scaling_by": spell.scaling_by,
        "sort_order": spell.sort_order,
        "is_active": spell.is_active,
        "is_srd": spell.is_srd,
        "srd_edited": spell.srd_edited,
        "edition": spell.edition,
    }


def _class_key(cls):
    return (cls.name.lower(), cls.pk)


@agent_tool(read_only=True)
def list_spells(
    ctx,
    level: int | None = None,
    school: str = "",
    class_id: int | None = None,
    class_name: str = "",
    edition: str = "",
    active_only: bool = False,
    name: str = "",
    limit: int = 25,
    offset: int = 0,
) -> dict[str, Any]:
    """List this club's spells.

    Read only. Club scoped. Any connection may read. Filters: `level` 0 to 9 (0 is
    cantrips), `school`, `class_id` or `class_name` (spells on that class's list),
    `edition` (2014 or 2024: rows for that edition and for both), `active_only` to hide
    deactivated spells, and `name` (text inside the name, ignoring case).

    Each row: spell_id, name, level, school, casting_time, range, verbal, somatic,
    material, duration, concentration, ritual, classes (class_id, name), attack,
    save_ability, damage_dice, damage_type, scaling_by, sort_order, is_active, is_srd,
    srd_edited, edition. The description and scaling come from get_spell. Rows are
    ordered by level, sort_order, name, id. Returns spells, srd_credits (for the SRD
    spells on the page), total, has_more, offset and limit.
    """
    qs = Spell.objects.for_club(ctx.club)
    if level is not None:
        if isinstance(level, bool) or not 0 <= level <= 9:
            raise ToolError("level must be a whole number from 0 to 9.")
        qs = qs.filter(level=level)
    school = school.strip().lower()
    if school:
        keys = [key for key, _label in SCHOOLS]
        if school not in keys:
            raise ToolError(f"Unknown school {school!r}. Use one of: {', '.join(keys)}.")
        qs = qs.filter(school=school)
    if class_id is not None or class_name.strip():
        classes = CharacterClass.objects.for_club(ctx.club)
        if class_id is not None:
            found = classes.filter(pk=class_id).first()
        else:
            found = classes.filter(name__iexact=class_name.strip()).first()
        if found is None:
            raise ToolError("No class in this club matches class_id or class_name.")
        qs = qs.filter(classes=found)
    if edition.strip():
        parsed = parse_edition(edition)
        if parsed is None:
            raise ToolError("edition must be 2014, 2024 or both.")
        if parsed:
            qs = qs.filter(edition_q(parsed))
    if active_only:
        qs = qs.filter(is_active=True)
    if name.strip():
        qs = qs.filter(name__icontains=name.strip())
    qs = qs.prefetch_related("classes").order_by("level", "sort_order", "name", "id")
    page, meta = paginate(qs, limit, offset)
    rows = [_row(spell) for spell in page]
    editions = [s.edition for s in page if s.is_srd]
    return {
        "spells": rows,
        "srd_credits": [_credit(c) for c in credits_for(editions)],
        **meta,
    }


@agent_tool(read_only=True)
def get_spell(ctx, spell_id: int) -> dict[str, Any]:
    """Get one spell with every field.

    Read only. Club scoped. Any connection may read. `spell_id` comes from list_spells.
    Returns the list_spells row plus description, scaling_table ({columns, rows}),
    scaling_text and srd_credit. srd_credit holds label, text, source_url and
    license_url for an SRD spell, and is null for any other.
    """
    spell = Spell.objects.for_club(ctx.club).prefetch_related("classes").filter(pk=spell_id).first()
    if spell is None:
        raise ToolError(f"No spell with id {spell_id} in this club.")
    credits = credits_for([spell.edition]) if spell.is_srd else ()
    return {
        **_row(spell),
        "description": spell.description,
        "scaling_table": dict(spell.scaling_table or {}),
        "scaling_text": spell.scaling_text,
        "srd_credit": _credit(credits[-1]) if credits else None,
    }


@agent_tool()
def propose_spell(
    ctx,
    mcp_ctx: Context,
    name: str = "",
    level: int | None = None,
    school: str | None = None,
    casting_time: str | None = None,
    range: str | None = None,
    verbal: bool | None = None,
    somatic: bool | None = None,
    material: str | None = None,
    duration: str | None = None,
    concentration: bool | None = None,
    ritual: bool | None = None,
    classes: list[int | str] | None = None,
    attack: str | None = None,
    save_ability: str | None = None,
    damage_dice: str | None = None,
    damage_type: str | None = None,
    description: str | None = None,
    scaling_by: str | None = None,
    scaling_table: dict[str, Any] | None = None,
    scaling_text: str | None = None,
    sort_order: int | None = None,
    edition: str | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a new spell.

    Never deletes. Nothing changes until a club admin approves it. Only a club
    admin's connection may propose; others are refused. Every problem is
    reported at once.

    Only `name` and `level` are required. Level 0 is a cantrip. The name has at
    most 60 characters and is unique per club within an edition, ignoring case.
    `classes` lists class ids or names, at most 20; a class must already exist.
    `scaling_table` needs `scaling_by`. `edition` is 2014, 2024 or both; left out,
    the spell is for both. See spells_rule in describe_mcp topic spells for the
    choice keys, the dice format and the field limits.

    Limits: name 60 chars, description 6000 chars, note 2000 chars,
    idempotency_key 200 chars.
    """
    return _submit(
        ctx,
        mcp_ctx,
        "spell_create",
        {
            "name": name,
            "level": level,
            "school": school,
            "casting_time": casting_time,
            "range": range,
            "verbal": verbal,
            "somatic": somatic,
            "material": material,
            "duration": duration,
            "concentration": concentration,
            "ritual": ritual,
            "classes": classes,
            "attack": attack,
            "save_ability": save_ability,
            "damage_dice": damage_dice,
            "damage_type": damage_type,
            "description": description,
            "scaling_by": scaling_by,
            "scaling_table": scaling_table,
            "scaling_text": scaling_text,
            "sort_order": sort_order,
            "edition": edition,
        },
        note,
        idempotency_key,
    )


@agent_tool()
def propose_spell_update(
    ctx,
    mcp_ctx: Context,
    spell_id: int | None = None,
    name: str | None = None,
    level: int | None = None,
    school: str | None = None,
    casting_time: str | None = None,
    range: str | None = None,
    verbal: bool | None = None,
    somatic: bool | None = None,
    material: str | None = None,
    duration: str | None = None,
    concentration: bool | None = None,
    ritual: bool | None = None,
    classes: list[int | str] | None = None,
    attack: str | None = None,
    save_ability: str | None = None,
    damage_dice: str | None = None,
    damage_type: str | None = None,
    description: str | None = None,
    scaling_by: str | None = None,
    scaling_table: dict[str, Any] | None = None,
    scaling_text: str | None = None,
    sort_order: int | None = None,
    is_active: bool | None = None,
    edition: str | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a change to a spell.

    Never deletes. Nothing changes until a club admin approves it. Only a club
    admin's connection may propose; others are refused. Every problem is
    reported at once.

    Name the spell by `spell_id` (from list_spells). Send only what changes.
    `classes` replaces the whole class list. `is_active` false deactivates, true
    reactivates. Changing an SRD spell marks it edited. Undo restores the earlier
    state. `edition` is 2014, 2024 or both. Left out, the edition stays. The name is
    unique within an edition; a "both" spell clashes with every edition. A blank
    text field clears it.

    Limits: name 60 chars, description 6000 chars, note 2000 chars,
    idempotency_key 200 chars.
    """
    return _submit(
        ctx,
        mcp_ctx,
        "spell_update",
        {
            "spell_id": spell_id,
            "name": name,
            "level": level,
            "school": school,
            "casting_time": casting_time,
            "range": range,
            "verbal": verbal,
            "somatic": somatic,
            "material": material,
            "duration": duration,
            "concentration": concentration,
            "ritual": ritual,
            "classes": classes,
            "attack": attack,
            "save_ability": save_ability,
            "damage_dice": damage_dice,
            "damage_type": damage_type,
            "description": description,
            "scaling_by": scaling_by,
            "scaling_table": scaling_table,
            "scaling_text": scaling_text,
            "sort_order": sort_order,
            "is_active": is_active,
            "edition": edition,
        },
        note,
        idempotency_key,
    )
