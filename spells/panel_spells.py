"""The Spells section of the character sheet. It adds one query: the character's picks."""

from django.urls import reverse

from accounts.permissions import membership_in
from character_build import adjustments, numbers, panel_numbers
from character_build.build import load_build

from . import casting, picks

_LISTS = (("cantrip", "cantrips_known", "Cantrips"), ("spell", "spells_prepared", "Prepared"))


def _count_text(title, picked, number):
    total = None if number is None else number.total
    if total is None:
        return f"{title} {picked}, no limit"
    return f"{title} {picked} of {total}"


def context(request, character):
    """Return the context of _panel_spells.html, or None for a character that casts no spells."""
    build = load_build(character)
    found = casting.sources(character, build=build)
    if not found:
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
        for list_name, target, title in _LISTS:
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
        blocks.append(
            {
                "label": source.label,
                "attack": work(("spell_attack", source.key)),
                "dc": work(("spell_dc", source.key)),
                "rows": rows,
            }
        )
    known = {s.key for s in found}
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
