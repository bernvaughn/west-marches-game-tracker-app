"""Shared edition helpers for change kinds that add character options.

Kinds use these to check an edition input, report name clashes within an
edition, find other pending proposals, and count characters a change hides.
"""

from django.db.models import Q

from character_options.editions import BOTH, club_edition, edition_label, parse_edition


def clean_edition(raw, errors):
    """Return the model value for an edition input.

    None gives "" (both). An invalid value sets `errors["edition"]` and gives None.
    A kind that keeps the old edition on update checks `"edition" in raw` first.
    """
    if raw is None:
        return BOTH
    value = parse_edition(raw)
    if value is None:
        errors["edition"] = "edition must be 2014, 2024 or both."
    return value


def clash_message(noun, name, scope, edition):
    """Return the message for a name that already exists.

    `edition` is the edition of the row or proposal that holds the name.
    """
    label = edition_label(edition)
    if edition == BOTH:
        label = label.lower()
    where = f" {scope}" if scope else ""
    return f"A {noun} named {name} already exists{where} for {label}."


def pending_payloads(club, kind_keys, exclude_ids=()):
    """Yield (change_id, kind, effective_payload) of live pending proposals.

    Live means pending and top level, or a child of a pending bundle. Rows in
    `exclude_ids` and children of those rows are skipped.
    """
    from agent_access.models import ProposedChange

    exclude = list(exclude_ids)
    qs = ProposedChange.objects.for_club(club).filter(
        status=ProposedChange.Status.PENDING, kind__in=list(kind_keys)
    )
    qs = qs.filter(Q(parent__isnull=True) | Q(parent__status=ProposedChange.Status.PENDING))
    if exclude:
        qs = qs.exclude(pk__in=exclude).exclude(parent_id__in=exclude)
    for change in qs.order_by("pk"):
        yield change.pk, change.kind, change.effective_payload


def state_matches(current, stored):
    """Return True when every stored key still has the stored value in `current`."""
    return all(current.get(key) == value for key, value in stored.items())


def hidden_pick_count(obj, new_edition):
    """Count characters with a pick of `obj` whose edition `new_edition` would not cover."""
    if new_edition == BOTH:
        return 0
    from character_build.models import CharacterChoice
    from character_options.services import pick_filters

    pick_q, _ = pick_filters(obj)
    if pick_q is None:
        return 0
    characters = {
        choice.character_id: choice.character
        for choice in CharacterChoice.objects.filter(pick_q).select_related("character__club")
    }
    return sum(
        1
        for character in characters.values()
        if (character.rules_edition or club_edition(character.club)) != new_edition
    )
