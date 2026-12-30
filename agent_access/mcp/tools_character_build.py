"""Agent tools: read subclasses, feats and features (A76). Stubs: M1 fills them."""

from collections import defaultdict
from typing import Any

from django.db.models import Case, IntegerField, Prefetch, Value, When
from django.db.models.functions import Coalesce

from character_ac.worn import works_out, worn_state
from character_build import ability_methods, ability_scores, choices, hit_points, numbers
from character_build import build as character_build
from character_build import feature_numbers as build_numbers
from character_build.training import Training
from character_options import effects as effect_rules
from character_options import rules
from character_options.models import (
    Background,
    CharacterClass,
    Feat,
    FeatureOption,
    OptionFeature,
    Species,
    Subclass,
)
from character_options.services import subclass_choices_by_class, subclasses_for_feature
from core import dice
from spells import casting, grants, picks
from spells.casting import slots as spell_slot_table
from spells.models import FeatureSpell

from .paging import paginate
from .server import ToolError, agent_tool

# source_type -> (model, OptionFeature field, rank in the list order)
_SOURCES = {
    "species": (Species, "species", 0),
    "classes": (CharacterClass, "character_class", 1),
    "subclasses": (Subclass, "subclass", 2),
    "backgrounds": (Background, "background", 3),
}


def _pick_value(pick):
    if pick.skill:
        return pick.skill
    return pick.feat_id or pick.option_id or pick.subclass_id or pick.weapon_id


def _sheet_numbers(sheet) -> list[dict[str, Any]]:
    """The worked sheet numbers, each with its base, lines and adjustment."""

    def line(item):
        return {
            "label": item.label,
            "amount": item.amount,
            "detail": item.detail,
            "counted": item.counted,
            "advantage": item.advantage,
        }

    rows = []
    for n in sheet.values():
        adj = n.adjustment
        rows.append(
            {
                "target": n.target,
                "key": n.key,
                "label": n.label,
                "total": n.total,
                "advantage": n.advantage,
                "base_kind": n.base_kind,
                "base": {"label": n.base.label, "amount": n.base.amount, "detail": n.base.detail},
                "lines": [line(item) for item in n.effects],
                "adjustment": {"amount": adj.amount, "note": adj.detail} if adj else None,
            }
        )
    return rows


def _total(sheet, target, key=""):
    number = sheet.get((target, key))
    return number.total if number is not None else None


def _pick_rows(all_picks, source, sheet) -> list[dict[str, Any]]:
    return [
        {
            "spell_id": p.spell_id,
            "name": p.spell.name,
            "level": p.spell.level,
            "list": p.list,
            "own_number": casting.own_number(p.spell, source, sheet),
            "at": p.at.isoformat(),
        }
        for p in all_picks
        if p.source_key == source.key
    ]


def _grant_spell(grant):
    return {
        "spell_id": grant.spell.pk,
        "name": grant.spell.name,
        "spell_level": grant.spell.level,
        "always_prepared": grant.always_prepared,
    }


def _spellcasting(character, state, sheet) -> dict[str, Any]:
    """The casting sources with their numbers and picks, and the slots."""
    found = casting.sources(character, build=state)
    all_picks = picks.for_character(character) if found else ()
    granted = defaultdict(list)
    species_labels = {}
    for grant in grants.for_character(character, build=state):
        granted[grant.source_key].append({**_grant_spell(grant), "from": grant.from_name})
        if grant.source_key.startswith("species-"):
            species_labels[grant.source_key] = grant.block_label
    rows = []
    for source in found:
        pick_rows = _pick_rows(all_picks, source, sheet)
        rows.append(
            {
                "key": source.key,
                "label": source.label,
                "ability": source.ability,
                "caster_type": source.progression,
                "class_id": source.class_id,
                "list_class_id": source.list_class_id,
                "granted": granted[source.key],
                "class_level": source.class_level,
                "spell_attack": _total(sheet, "spell_attack", source.key),
                "save_dc": _total(sheet, "spell_dc", source.key),
                "cantrips_known": _total(sheet, "cantrips_known", source.key),
                "spells_prepared": _total(sheet, "spells_prepared", source.key),
                "max_spell_level": casting.max_spell_level(source, build=state),
                "cantrips_picked": sum(1 for p in pick_rows if p["list"] == "cantrip"),
                "spells_picked": sum(1 for p in pick_rows if p["list"] == "spell"),
                "picks": pick_rows,
            }
        )
    for key, label in species_labels.items():
        rows.append(
            {
                "key": key,
                "label": label,
                "ability": None,
                "caster_type": None,
                "class_id": None,
                "list_class_id": None,
                "granted": granted[key],
                "class_level": state.total,
                "spell_attack": None,
                "save_dc": None,
                "cantrips_known": None,
                "spells_prepared": None,
                "max_spell_level": 0,
                "cantrips_picked": 0,
                "spells_picked": 0,
                "picks": [],
            }
        )
    table = spell_slot_table(character, build=state)
    pact = None
    if table.pact is not None:
        pact = {
            "count": _total(sheet, "pact_slots") or 0,
            "level": table.pact[1],
            "working": table.pact_working,
        }
    return {
        "sources": rows,
        "slots": {
            "levels": {
                str(n): _total(sheet, "spell_slots", str(n)) or 0
                for n, count in enumerate(table.levels, 1)
                if count
            },
            "caster_level": table.caster_level,
            "working": table.working,
            "pact": pact,
        },
    }


def _row_parts(row, state) -> dict:
    """Parts of a granted feature with no choice. Picks carry their own."""
    if row.feature is None or row.feature.choice_kind:
        return {}
    slot = state.parts_slots.get(row.feature.pk)
    return dict(slot.parts or {}) if slot is not None else {}


def _pending_parts(character, state) -> list[dict[str, Any]]:
    kinds = {Feat: "feat", FeatureOption: "option"}
    rows = []
    for p in character_build.pending_parts(character, build=state):
        by_id = {e.get("id"): e for e in p.source.effects or []}
        rows.append(
            {
                "feature_id": p.feature.pk,
                "feature_name": p.feature.name,
                "slot": p.slot,
                "source_type": kinds.get(type(p.source), "feature"),
                "source_id": p.source.pk,
                "source_name": p.source.name,
                "effect_ids": list(p.effect_ids),
                "effects": [effect_rules.describe(by_id[i]) for i in p.effect_ids if i in by_id],
            }
        )
    return rows


def _abilities(character) -> dict[str, Any]:
    """How a character's six base ability scores were made, and the latest roll."""
    keys = ability_methods.ability_keys()
    base = {k: getattr(character, k) for k in keys}
    method = character.ability_method or ""
    has_scores = any(v is not None for v in base.values())
    label = ability_methods.BASE_LABELS[method] if (method or has_scores) else ""
    roll = ability_scores.latest_roll(character)
    return {
        "method": method,
        "method_label": label,
        "base": base,
        "latest_roll": _roll(roll) if roll else None,
    }


def _roll(roll) -> dict[str, Any]:
    try:
        words = dice.describe(roll.formula)
    except dice.FormulaError:
        words = ""
    return {
        "formula": roll.formula,
        "formula_words": words,
        "totals": list(roll.totals),
        "at": roll.at.isoformat(),
    }


def _hit_points(character, state) -> dict[str, Any]:
    """Return the hit point levels, the pending levels and the club rule."""
    rows = hit_points.levels(character, build=state)
    hand = hit_points.has_hand_number(character, build=state)
    levels = [
        {
            "class_id": lv.character_class.pk if lv.character_class else None,
            "class_name": lv.class_name,
            "class_level": lv.class_level,
            "die": lv.die,
            "method": lv.method,
            "value": lv.value,
            "pending": lv.pending,
            "first_level": lv.first_level,
            "fixed_value": hit_points.fixed_value(lv.die),
        }
        for lv in rows
    ]
    pending = [
        {k: lv[k] for k in ("class_id", "class_name", "class_level", "die")}
        for lv in levels
        if lv["pending"]
    ]
    return {
        "rule": hit_points.rule_for(character.club_id),
        "hand_number": hand,
        "max_hp_entered": character.max_hp if hand else None,
        "levels": levels,
        "pending_levels": pending,
    }


def build_block(character, *, training=None) -> dict[str, Any]:
    """Return the `build` block of get_character. Loads the build once."""
    if training is None:
        training = Training(character, character_build.load_build(character))
    state = training.state
    # Load the worn state once. MCP has no request memo, so a second load is a second query set.
    ws = worn_state(character, build=state)
    worn_for_numbers = ws if works_out(character, ws) else None
    sheet = numbers.sheet_numbers(character, build=state, worn=worn_for_numbers)
    class_levels = []
    for cl in state.levels:
        sub = character_build.chosen_subclass(character, cl.character_class, build=state)
        class_levels.append(
            {
                "class_id": cl.character_class.pk,
                "class_name": cl.character_class.name,
                "level": cl.level,
                "subclass_id": sub.pk if sub else None,
                "subclass_name": sub.name if sub else "",
            }
        )
    saves = [
        {
            "key": r.key,
            "label": r.label,
            "proficient": r.proficient,
            "modifier": r.modifier,
            "modifier_text": r.modifier_text,
            "sources": list(r.sources),
        }
        for r in character_build.save_rows(character, build=state)
    ]
    skills = [
        {
            "key": r.key,
            "label": r.label,
            "ability": r.ability,
            "proficient": r.proficient,
            "expertise": r.expertise,
            "modifier": r.modifier,
            "modifier_text": r.modifier_text,
            "sources": list(r.sources),
        }
        for r in character_build.skill_rows(character, build=state)
    ]
    features = []
    for row in character_build.active_features(character, build=state):
        row_numbers = build_numbers.for_row(row, state)
        features.append(
            {
                "uses_text": row_numbers.uses_text,
                "level_values": row_numbers.level_values,
                "feature_id": row.feature.pk if row.feature else None,
                "feat_id": row.feat.pk if row.feat else None,
                "name": row.name,
                "level": row.level,
                "source_type": row.source_kind,
                "source_name": row.source_name,
                "picks": [
                    {
                        "slot": p.slot,
                        "value": _pick_value(p),
                        "value_text": p.value_text(),
                        "note": p.note,
                        "parts": dict(p.parts or {}),
                    }
                    for p in row.picks
                ],
                "parts": _row_parts(row, state),
            }
        )
    pending = [
        {
            "feature_id": s.feature.pk,
            "feature_name": s.feature.name,
            "slot": s.slot,
            "choice_kind": s.feature.choice_kind,
            "allowed_count": len(
                choices.allowed_values(character, s.feature, slot=s.slot, build=state)
            ),
        }
        for s in character_build.pending_choices(character, build=state)
    ]
    return {
        "total_level": state.total,
        "level_is_blank": character.level is None,
        "proficiency_bonus": character_build.proficiency_bonus(state.total),
        "class_levels": class_levels,
        "saves": saves,
        "skills": skills,
        "tools": [
            {"key": row.key, "label": row.label, "sources": list(row.sources)}
            for row in character_build.tool_rows(character, build=state)
        ],
        "resistances": [
            {"key": row.key, "label": row.label, "sources": list(row.sources)}
            for row in character_build.resistance_rows(character, build=state)
        ],
        **training.as_dict(),
        "features": features,
        "pending_choices": pending,
        "sheet_numbers": _sheet_numbers(sheet),
        "ac_method": ws.method,
        "worn": [
            {
                "item_id": mark.item_id,
                "item_name": mark.item.name,
                "role": mark.role,
                "counts": ws.is_held(mark.item_id),
            }
            for mark in ws.marks
        ],
        "pending_parts": _pending_parts(character, state),
        "abilities": _abilities(character),
        "hit_points": _hit_points(character, state),
        "spellcasting": _spellcasting(character, state, sheet),
    }


@agent_tool(read_only=True)
def list_subclasses(
    ctx,
    class_id: int | None = None,
    active_only: bool = False,
    limit: int = 25,
    offset: int = 0,
) -> dict[str, Any]:
    """List the subclasses of this club's classes.

    Read only. Club scoped. Any connection may read. `class_id` limits the list
    to one class (from list_character_options). `active_only` hides deactivated
    subclasses.

    Each row: subclass_id, class_id, class_name, spell_list_class_id, spell_list_class_name,
    name, description, sort_order,
    is_active, is_srd, srd_edited, edition. Rows are ordered by class sort order and name, then
    sort_order, name, id. Returns subclasses, total, has_more, offset and limit.
    """
    qs = Subclass.objects.for_club(ctx.club).select_related("character_class", "spell_list_class")
    if class_id is not None:
        if not CharacterClass.objects.for_club(ctx.club).filter(pk=class_id).exists():
            raise ToolError(f"No class with id {class_id} in this club.")
        qs = qs.filter(character_class_id=class_id)
    if active_only:
        qs = qs.filter(is_active=True)
    qs = qs.order_by(
        "character_class__sort_order",
        "character_class__name",
        "character_class_id",
        "sort_order",
        "name",
        "id",
    )
    page, meta = paginate(qs, limit, offset)
    rows = [
        {
            "subclass_id": s.pk,
            "class_id": s.character_class_id,
            "class_name": s.character_class.name,
            "spell_list_class_id": s.spell_list_class_id,
            "spell_list_class_name": s.spell_list_class.name if s.spell_list_class else None,
            "name": s.name,
            "description": s.description,
            "sort_order": s.sort_order,
            "is_active": s.is_active,
            "is_srd": s.is_srd,
            "srd_edited": s.srd_edited,
            "edition": s.edition,
        }
        for s in page
    ]
    return {"subclasses": rows, **meta}


@agent_tool(read_only=True)
def list_feats(
    ctx,
    category: str = "",
    active_only: bool = False,
    limit: int = 25,
    offset: int = 0,
) -> dict[str, Any]:
    """List this club's feats.

    Read only. Club scoped. Any connection may read. `category` is blank for
    all, or origin, general, fighting_style, epic_boon or other. `active_only`
    hides deactivated feats.

    Each row: feat_id, name, category, prerequisite, repeatable, description,
    sort_order, is_active, is_srd, srd_edited, edition, effects. Rows are ordered by sort_order,
    name, id.
    Returns feats, total, has_more, offset and limit.
    """
    category = category.strip()
    qs = Feat.objects.for_club(ctx.club)
    if category:
        if category not in rules.FEAT_CATEGORY_KEYS:
            keys = ", ".join(sorted(rules.FEAT_CATEGORY_KEYS))
            raise ToolError(f"Unknown category {category!r}. Use one of: {keys}.")
        qs = qs.filter(category=category)
    if active_only:
        qs = qs.filter(is_active=True)
    page, meta = paginate(qs.order_by("sort_order", "name", "id"), limit, offset)
    rows = [
        {
            "feat_id": f.pk,
            "name": f.name,
            "category": f.category,
            "prerequisite": f.prerequisite,
            "repeatable": f.repeatable,
            "description": f.description,
            "sort_order": f.sort_order,
            "is_active": f.is_active,
            "is_srd": f.is_srd,
            "srd_edited": f.srd_edited,
            "edition": f.edition,
            "effects": list(f.effects or []),
        }
        for f in page
    ]
    return {"feats": rows, **meta}


@agent_tool(read_only=True)
def list_option_features(
    ctx,
    source_type: str = "",
    source_id: int | None = None,
    active_only: bool = False,
    limit: int = 25,
    offset: int = 0,
) -> dict[str, Any]:
    """List the features of species, classes, subclasses and backgrounds.

    Read only. Club scoped. Any connection may read. `source_type` is blank for
    all, or species, classes, subclasses or backgrounds. `source_id` limits the
    list to one source. `active_only` hides deactivated features.

    Each row: feature_id, source_type, source_id, source_name, name, level,
    description, sort_order, is_active, is_srd, srd_edited, edition, grants_skills,
    grants_saves, grants_tools,
    choice_kind, choice_count, choice_count_kind, choice_from, class_role, uses_kind, uses_count,
    uses_ability, recharge, recharge_dice, restore_with, resource, level_table, formulas,
    effects, subclasses, options and spells.
    Each spell grant has spell_id, name, spell_level, level, always_prepared and option
    (an option name, or null for a grant to everyone).
    For a class feature with choice_kind "subclass", subclasses lists the active
    subclasses of the class for the feature's edition, as subclass_id, name and
    edition, in sort order. It is empty for other rows. Each option has
    option_id, name, description, sort_order, is_active, is_srd, srd_edited and effects.
    Rows are ordered by
    source type, source, level, sort_order, name, id. Returns features, total,
    has_more, offset and limit.
    """
    source_type = source_type.strip()
    qs = OptionFeature.objects.for_club(ctx.club)
    if source_id is not None and not source_type:
        raise ToolError("source_id needs source_type.")
    if source_type:
        if source_type not in _SOURCES:
            raise ToolError(
                f"Unknown source_type {source_type!r}. Use species, classes, subclasses "
                "or backgrounds."
            )
        model, field, _rank = _SOURCES[source_type]
        if source_id is not None:
            if not model.objects.for_club(ctx.club).filter(pk=source_id).exists():
                raise ToolError(f"No {source_type[:-1]} with id {source_id} in this club.")
            qs = qs.filter(**{f"{field}_id": source_id})
        else:
            qs = qs.filter(**{f"{field}__isnull": False})
    if active_only:
        qs = qs.filter(is_active=True)
    options = FeatureOption.objects.order_by("sort_order", "name", "id")
    if active_only:
        options = options.filter(is_active=True)
    qs = (
        qs.select_related("species", "character_class", "subclass", "background")
        .prefetch_related(
            Prefetch("options", queryset=options, to_attr="listed_options"),
            Prefetch(
                "spell_grants",
                queryset=FeatureSpell.objects.for_club(ctx.club)
                .filter(spell__club=ctx.club)
                .select_related("spell", "option"),
            ),
        )
        .annotate(
            type_rank=Case(
                When(species__isnull=False, then=Value(0)),
                When(character_class__isnull=False, then=Value(1)),
                When(subclass__isnull=False, then=Value(2)),
                default=Value(3),
                output_field=IntegerField(),
            ),
            source_sort=Coalesce(
                "species__sort_order",
                "character_class__sort_order",
                "subclass__sort_order",
                "background__sort_order",
            ),
            source_name_sort=Coalesce(
                "species__name", "character_class__name", "subclass__name", "background__name"
            ),
            source_pk=Coalesce("species_id", "character_class_id", "subclass_id", "background_id"),
        )
        .order_by(
            "type_rank",
            "source_sort",
            "source_name_sort",
            "source_pk",
            "level",
            "sort_order",
            "name",
            "id",
        )
    )
    page, meta = paginate(qs, limit, offset)
    names = {0: "species", 1: "classes", 2: "subclasses", 3: "backgrounds"}
    by_class = subclass_choices_by_class(ctx.club, page)
    rows = []
    for f in page:
        source = f.species or f.character_class or f.subclass or f.background
        rows.append(
            {
                "feature_id": f.pk,
                "source_type": names[f.type_rank],
                "source_id": f.source_pk,
                "source_name": source.name,
                "name": f.name,
                "level": f.level,
                "description": f.description,
                "sort_order": f.sort_order,
                "is_active": f.is_active,
                "is_srd": f.is_srd,
                "srd_edited": f.srd_edited,
                "edition": f.edition,
                "grants_skills": list(f.grants_skills or []),
                "grants_saves": list(f.grants_saves or []),
                "grants_tools": list(f.grants_tools or []),
                "choice_kind": f.choice_kind,
                "choice_count": f.choice_count,
                "choice_count_kind": f.choice_count_kind,
                "choice_from": list(f.choice_from or []),
                "class_role": f.class_role,
                "uses_kind": f.uses_kind,
                "uses_count": f.uses_count,
                "uses_ability": f.uses_ability,
                "recharge": f.recharge,
                "recharge_dice": f.recharge_dice,
                "restore_with": dict(f.restore_with or {}),
                "resource": f.resource,
                "level_table": dict(f.level_table or {}),
                "formulas": list(f.formulas or []),
                "effects": list(f.effects or []),
                "subclasses": [
                    {"subclass_id": s.pk, "name": s.name, "edition": s.edition}
                    for s in subclasses_for_feature(f, by_class)
                ],
                "spells": [
                    {
                        **_grant_spell(grant),
                        "level": grant.level,
                        "option": grant.option.name if grant.option_id else None,
                    }
                    for grant in f.spell_grants.all()
                ],
                "options": [
                    {
                        "option_id": o.pk,
                        "name": o.name,
                        "description": o.description,
                        "sort_order": o.sort_order,
                        "is_active": o.is_active,
                        "is_srd": o.is_srd,
                        "srd_edited": o.srd_edited,
                        "effects": list(o.effects or []),
                    }
                    for o in f.listed_options
                ],
            }
        )
    return {"features": rows, **meta}
