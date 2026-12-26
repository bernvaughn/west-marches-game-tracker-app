"""The Spells section of the character sheet. It adds one query: the character's picks."""

from django.urls import reverse

from accounts.permissions import membership_in
from character_build import adjustments, numbers, panel_numbers
from character_build.build import load_build
from character_options import rules
from core.formatting import format_modifier

from . import casting, grants, pick_service, picks, swaps

_ORDINALS = {1: "1st", 2: "2nd", 3: "3rd"}
_ABILITY_NAMES = {key: label for key, _short, label in rules.ABILITIES}
_LISTS = (("cantrip", "cantrips_known", "Cantrips"), ("spell", "spells_prepared", "Prepared"))


def _count_text(title, picked, number):
    total = None if number is None else number.total
    if total is None:
        return f"{title} {picked}, no limit"
    return f"{title} {picked} of {total}"


def _item(spell, source, shown, level, origin=""):
    """Return one spell row: the spell, its own number and its chips, and where it came from."""
    return {
        "spell": spell,
        "own": casting.own_number(spell, source, shown) if source is not None else "",
        "chips": casting.own_chips(spell, source, shown, level),
        "from": origin,
    }


def _granted_rows(always, key, source, shown, level):
    """Return the always-prepared spells of one source, each with its origin."""
    rows = [
        _item(g.spell, source, shown, level, g.from_name) for g in always if g.source_key == key
    ]
    return sorted(rows, key=lambda r: (r["spell"].level, r["spell"].name))


_FILTER_MIN = 6


def _level_chip_label(level):
    if level == 0:
        return "Cantrips"
    return _ORDINALS.get(level, f"{level}th")


def _filters(items):
    """Return the filter chips for the rows, or None when there are too few rows to filter."""
    if len(items) < _FILTER_MIN:
        return None
    spells = [i["spell"] for i in items]
    return {
        "levels": [
            {"value": v, "label": _level_chip_label(v)} for v in sorted({s.level for s in spells})
        ],
        "concentration": any(s.concentration for s in spells),
        "ritual": any(s.ritual for s in spells),
    }


def context(request, character):
    """Return the context of _panel_spells.html, or None for a character that casts no spells."""
    build = load_build(character)
    found = casting.sources(character, build=build)
    granted = grants.for_character(character, build=build)
    always = [g for g in granted if g.always_prepared]
    if not found and not always:
        return None
    shown = numbers.sheet_numbers(character)
    picked = picks.for_character(character)
    user = getattr(request, "user", None)
    allowed = bool(user is not None and adjustments.can_adjust(user, character))
    membership = membership_in(user, character.club_id) if user is not None else None
    slug = character.club.slug

    def work(key):
        number = shown.get(key)
        if number is None:
            return None
        url = panel_numbers.adjust_url(slug, character.pk, number) if allowed else ""
        return panel_numbers.working(number, url)

    can_choose = False
    blocks = []
    for source in found:
        rows = []
        lists = () if picks.is_grant_only(source, granted) else _LISTS
        for list_name, target, title in lists:
            mine = [p for p in picked if p.source_key == source.key and p.list == list_name]
            number = shown.get((target, source.key))
            rows.append(
                {
                    "text": _count_text(title, len(mine), number),
                    "working": work((target, source.key)),
                    "picks": [
                        _item(p.spell, source, shown, character.level)
                        for p in sorted(mine, key=lambda p: (p.spell.level, p.spell.name))
                    ],
                    "title": title,
                }
            )
            if not can_choose:
                can_choose = picks.can_add(
                    membership, character, source, list_name, picks=picked, build=build
                )
        if not lists and not can_choose:
            can_choose = picks.can_add(
                membership, character, source, "cantrip", picks=picked, build=build
            )
        blocks.append(
            {
                "granted": _granted_rows(always, source.key, source, shown, character.level),
                "label": source.label,
                "ability": _ABILITY_NAMES.get(source.ability, ""),
                "attack_text": format_modifier(
                    getattr(shown.get(("spell_attack", source.key)), "total", None)
                ),
                "attack": work(("spell_attack", source.key)),
                "dc": work(("spell_dc", source.key)),
                "rows": rows,
            }
        )
    known = {s.key for s in found}
    labels = {g.source_key: g.block_label for g in always if g.source_key not in known}
    for key, label in labels.items():
        blocks.append(
            {
                "granted": _granted_rows(always, key, None, shown, character.level),
                "label": label,
                "ability": "",
                "attack_text": "",
                "attack": None,
                "dc": None,
                "rows": [],
            }
        )
    orphans = [
        _item(p.spell, None, shown, character.level) for p in picked if p.source_key not in known
    ]
    items = list(orphans)
    for block in blocks:
        items += block["granted"]
        for row in block["rows"]:
            items += row["picks"]
    result = casting.slots(character, build=build)
    slot_rows = []
    for key, number in shown.items():
        if key[0] == "spell_slots":
            level = int(key[1])
            slot_rows.append(
                {
                    "level": level,
                    "label": _ORDINALS.get(level, f"{level}th"),
                    "total": number.total,
                    "pips": range(number.total or 0),
                    "working": work(key),
                }
            )
    slot_rows.sort(key=lambda r: r["level"])
    pact = None
    if result.pact is not None:
        pact = {
            "level": result.pact[1],
            "label": _ORDINALS.get(result.pact[1], f"{result.pact[1]}th"),
            "pips": range(result.pact[0]),
            "working": work(("pact_slots", "")),
        }
    return {
        "character": character,
        "blocks": blocks,
        "orphans": orphans,
        "spell_filters": _filters(items),
        "slot_rows": slot_rows,
        "pact": pact,
        "slot_working": result.working,
        "choose_url": reverse("spells:choose", args=[slug, character.pk]) if can_choose else "",
    }


def _level_title(level):
    if level == 0:
        return "Cantrips"
    return f"{_ORDINALS.get(level, f'{level}th')} level"


def print_levels(character):
    """Return the spells to print: ``[{"title", "names"}]``, one group per spell level.

    Takes the picks and the always-prepared grants of current casting sources, once each.
    """
    build = load_build(character)
    current = {s.key for s in casting.sources(character, build=build)}
    spells = {
        p.spell.pk: p.spell for p in picks.for_character(character) if p.source_key in current
    }
    for grant in grants.for_character(character, build=build):
        if grant.always_prepared and grant.source_key in current:
            spells[grant.spell.pk] = grant.spell
    by_level = {}
    for spell in spells.values():
        by_level.setdefault(spell.level, []).append(spell.name)
    return [
        {"title": _level_title(level), "names": sorted(by_level[level], key=str.lower)}
        for level in sorted(by_level)
    ]


def notice_context(request, character):
    """Return the context of _pick_notice.html, or None when no notice shows."""
    user = getattr(request, "user", None) if request is not None else None
    if user is None:
        return None
    membership = membership_in(user, character.club_id)
    if not pick_service.may_choose(membership, character):
        return None
    labels = pick_service.pending(character, build=load_build(character))
    offer = swaps.open_offers(character).first()
    if not labels and offer is None:
        return None
    slug = character.club.slug
    url = reverse("spells:choose", args=[slug, character.pk])
    swap_url = reverse("spells:swap", args=[slug, character.pk, offer.pk]) if offer else ""
    return {"labels": labels, "url": url, "swap_url": swap_url}
