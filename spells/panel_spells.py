"""The Spells section of the character sheet. It adds one query: the character's picks."""

from django.urls import reverse

from accounts.permissions import membership_in
from character_build import adjustments, numbers, panel_numbers
from character_build.build import load_build

from . import casting, grants, pick_service, picks, swaps

_ORDINALS = {1: "1st", 2: "2nd", 3: "3rd"}
_LISTS = (("cantrip", "cantrips_known", "Cantrips"), ("spell", "spells_prepared", "Prepared"))


def _count_text(title, picked, number):
    total = None if number is None else number.total
    if total is None:
        return f"{title} {picked}, no limit"
    return f"{title} {picked} of {total}"


def _granted_rows(always, key, source, shown):
    """Return the always-prepared spells of one source, each with its origin."""
    rows = [
        {
            "spell": g.spell,
            "from": g.from_name,
            "own": casting.own_number(g.spell, source, shown) if source is not None else "",
        }
        for g in always
        if g.source_key == key
    ]
    return sorted(rows, key=lambda r: (r["spell"].level, r["spell"].name))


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
                        {"spell": p.spell, "own": casting.own_number(p.spell, source, shown)}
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
                "granted": _granted_rows(always, source.key, source, shown),
                "label": source.label,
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
                "granted": _granted_rows(always, key, None, shown),
                "label": label,
                "attack": None,
                "dc": None,
                "rows": [],
            }
        )
    orphans = [p.spell for p in picked if p.source_key not in known]
    result = casting.slots(character, build=build)
    slot_rows = []
    for key, number in shown.items():
        if key[0] == "spell_slots":
            slot_rows.append({"level": int(key[1]), "total": number.total, "working": work(key)})
    slot_rows.sort(key=lambda r: r["level"])
    pact = None
    if result.pact is not None:
        pact = {"level": result.pact[1], "working": work(("pact_slots", ""))}
    return {
        "character": character,
        "blocks": blocks,
        "orphans": orphans,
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
