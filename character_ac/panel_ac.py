"""The Armor class sheet section."""

from django.urls import reverse

from character_build import numbers
from items import armor

from . import ac, method, worn
from .models import CharacterAc

ROLE_LABELS = dict(armor.ROLES)


def _value_text(value):
    return "—" if value is None else str(value)


def base_text(base):
    """Return the base line, such as "Unarmored Defense: 10 + 2 Dex + 3 Con = 15"."""
    value = _value_text(base.amount)
    if not base.detail or base.detail == value:
        return f"{base.label}: {value}"
    return f"{base.label}: {base.detail} = {value}"


def _marks(request, character, state, allowed):
    marks = []
    for mark in state.marks:
        link = ""
        if allowed:
            link = reverse(
                "character_ac:worn", args=[character.club.slug, character.pk, mark.item_id]
            )
        marks.append(
            {
                "name": mark.item.name,
                "role": ROLE_LABELS.get(mark.role, mark.role),
                "held": state.is_held(mark.item_id),
                "url": link,
            }
        )
    return marks


def _method_url(character, to):
    return reverse("character_ac:method", args=[character.club.slug, character.pk]) + f"?to={to}"


def context(request, character):
    """Return the template context for _panel_ac.html."""
    user = getattr(request, "user", None)
    number = numbers.sheet_numbers(character)[("ac", "")]
    state = worn.worn_state(character)
    worked = worn.works_out(character, state)
    auto = worked and state.method == CharacterAc.Method.HAND
    allowed = bool(user is not None and method.can_work_out(user, character))
    result = {
        "character": character,
        "total": _value_text(number.total),
        "worked": worked,
        "auto": auto,
        "can_adjust": allowed,
        "marks": _marks(request, character, state, allowed),
    }
    if worked:
        found = ac.candidates(character)
        pair = ac.with_and_without_shield(character)
        go_back = allowed and method.can_go_back(user, character)
        result.update(
            base_text=base_text(number.base),
            lines=number.effects,
            others=[c for c in found if not c.used],
            pair=pair,
            can_go_back=go_back and not auto,
            ask_gm=allowed and not go_back and not auto,
            work_out_url=_method_url(character, CharacterAc.Method.WORKED)
            if auto and allowed
            else "",
            back_url=_method_url(character, CharacterAc.Method.HAND) if go_back else "",
        )
    else:
        after = method.preview(character, CharacterAc.Method.WORKED).after
        result.update(
            hand_text=_value_text(character.armor_class),
            worked_text=_value_text(after),
            work_out_url=_method_url(character, CharacterAc.Method.WORKED) if allowed else "",
        )
    return result
