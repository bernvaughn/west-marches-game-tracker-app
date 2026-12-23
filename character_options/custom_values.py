"""Link custom species, class and background text to options an admin adds later."""

from collections import Counter

from django.db import transaction

from accounts.models import Membership
from character_options.kinds import KINDS
from character_options.models import CustomValueReview, OptionFeature
from character_options.services import create_option, match_option
from core.request_memo import memo
from player_characters import classes
from player_characters.models import Character, CharacterAddedClass
from player_items.models import PlayerNotice

_SHEET_KEYS = {"classes": "char_class", "species": "species", "backgrounds": "background"}
_REVIEW_FK = {"species": "species", "classes": "character_class", "backgrounds": "background"}


def value_key(text):
    """Normalize typed text: collapse spaces and ignore case."""
    return " ".join(text.split()).casefold()


def _kept_keys(club, kind_slug):
    rows = CustomValueReview.objects.for_club(club).filter(
        kind=kind_slug, outcome=CustomValueReview.Outcome.KEPT
    )
    return set(rows.values_list("character_id", "value_key"))


def _unlinked(club, kind_slug):
    kind = KINDS[kind_slug]
    return (
        Character.objects.for_club(club)
        .filter(**{f"{kind.character_fk_field}__isnull": True})
        .exclude(**{kind.character_text_field: ""})
        .select_related("owner__user")
        .order_by("name", "pk")
    )


def pending_groups(club, kind_slug=None):
    """Return groups of characters whose custom text has no option and no kept review."""
    groups = []
    for slug in [kind_slug] if kind_slug else sorted(KINDS):
        kind = KINDS[slug]
        kept = _kept_keys(club, slug)
        by_key = {}
        for character in _unlinked(club, slug):
            text = getattr(character, kind.character_text_field)
            key = value_key(text)
            if not key or (character.pk, key) in kept:
                continue
            by_key.setdefault(key, []).append((character, " ".join(text.split())))
        for key, rows in by_key.items():
            counts = Counter(spelling for _, spelling in rows)
            display = sorted(counts, key=lambda s: (-counts[s], s))[0]
            groups.append(
                {
                    "kind": slug,
                    "key": key,
                    "display": display,
                    "characters": [c for c, _ in rows],
                    "suggested": match_option(club, kind.model, display),
                }
            )
    groups.sort(key=lambda g: (g["kind"], g["display"]))
    return groups


def options_needing_features(club):
    """Return options added from a custom value that still have no feature of their own."""
    result = []
    reviews = (
        CustomValueReview.objects.for_club(club)
        .filter(outcome=CustomValueReview.Outcome.ADDED, prompt_dismissed=False)
        .select_related("species", "character_class", "background")
    )
    seen = set()
    for review in reviews:
        option = getattr(review, _REVIEW_FK[review.kind])
        if option is None or (review.kind, option.pk) in seen:
            continue
        seen.add((review.kind, option.pk))
        features = OptionFeature.objects.filter(**{_REVIEW_FK[review.kind]: option}).exclude(
            choice_kind="subclass"
        )
        if not features.exists():
            result.append({"kind": review.kind, "option": option})
    return result


def pending_total(club):
    """Count pending groups and options, once for each request."""
    return memo(("pending_total", club.pk), lambda: _pending_total(club))


def _pending_total(club):
    """Count pending groups and options needing features, with few queries."""
    kept = set(
        CustomValueReview.objects.for_club(club)
        .filter(outcome=CustomValueReview.Outcome.KEPT)
        .values_list("kind", "character_id", "value_key")
    )
    total = 0
    for slug, kind in KINDS.items():
        keys = set()
        rows = (
            Character.objects.for_club(club)
            .filter(**{f"{kind.character_fk_field}__isnull": True})
            .exclude(**{kind.character_text_field: ""})
            .values_list("pk", kind.character_text_field)
        )
        for pk, text in rows:
            key = value_key(text)
            if key and (slug, pk, key) not in kept:
                keys.add(key)
        total += len(keys)
    added = (
        CustomValueReview.objects.for_club(club)
        .filter(outcome=CustomValueReview.Outcome.ADDED, prompt_dismissed=False)
        .values_list("kind", "species_id", "character_class_id", "background_id")
        .distinct()
    )
    options = {}
    for slug, sp, cl, bg in added:
        option_id = {"species": sp, "classes": cl, "backgrounds": bg}[slug]
        if option_id:
            options[(slug, option_id)] = _REVIEW_FK[slug]
    if options:
        with_features = set(
            OptionFeature.objects.for_club(club)
            .exclude(choice_kind="subclass")
            .values_list("species_id", "character_class_id", "background_id")
        )
        for (slug, option_id), _field in options.items():
            index = {"species": 0, "classes": 1, "backgrounds": 2}[slug]
            if not any(row[index] == option_id for row in with_features):
                total += 1
    return total


def add_and_link(club, kind_slug, key, name, edition, by):
    """Create the option, then link every pending character of the group to it."""
    with transaction.atomic():
        option = create_option(kind_slug, club, name, edition)
        result = link_group(club, kind_slug, key, option, "added", by)
    return option, result


def match_and_link(club, kind_slug, key, option, by):
    return link_group(club, kind_slug, key, option, "matched", by)


def _notice(club, character, kind_slug, old, new, outcome):
    label = KINDS[kind_slug].singular.lower()
    if outcome == "kept":
        text = f"A club admin kept your custom {label} “{old}” as it is."
    elif old == new:
        text = f"A club admin linked your {label} “{new}” to the club option."
    else:
        text = f"A club admin linked your {label} “{old}” to the club option “{new}”."
    PlayerNotice.objects.create(
        membership=character.owner,
        club=club,
        character=character,
        kind=PlayerNotice.Kind.GENERIC,
        text=text,
    )


def link_group(club, kind_slug, key, option, outcome, by):
    """Link the pending characters of one group to ``option``.

    Returns ``(linked, skipped)`` as two lists of characters. A second call links nothing.
    """
    kind = KINDS[kind_slug]
    text_field = kind.character_text_field
    fk_field = kind.character_fk_field
    linked, skipped = [], []
    membership = Membership.objects.filter(user=by, club=club).first()
    with transaction.atomic():
        kept = _kept_keys(club, kind_slug)
        locked = list(
            Character.objects.select_for_update()
            .filter(pk__in=[c.pk for c in _unlinked(club, kind_slug)])
            .select_related("owner__user")
        )
        for character in locked:
            old = getattr(character, text_field)
            if value_key(old) != key or (character.pk, key) in kept:
                continue
            if (
                kind_slug == "classes"
                and CharacterAddedClass.objects.filter(
                    character=character, character_class=option
                ).exists()
            ):
                skipped.append(character)
                continue
            before = classes.edit_snapshot(character) if kind_slug == "classes" else None
            setattr(character, fk_field, option)
            setattr(character, text_field, option.name)
            character.save(update_fields=[fk_field, text_field])
            if before is not None:
                classes.record_edit(character, before, by=membership)
            CustomValueReview.objects.create(
                club=club,
                character=character,
                kind=kind_slug,
                proposed=old,
                value_key=key,
                outcome=outcome,
                final_name=option.name,
                reviewed_by=by,
                **{_REVIEW_FK[kind_slug]: option},
            )
            _notice(club, character, kind_slug, old, option.name, outcome)
            linked.append(character)
    return linked, skipped


def keep_custom(club, kind_slug, character, by):
    """Mark one character's custom value as accepted as typed. The sheet does not change."""
    kind = KINDS[kind_slug]
    text = getattr(character, kind.character_text_field)
    with transaction.atomic():
        review = CustomValueReview.objects.create(
            club=club,
            character=character,
            kind=kind_slug,
            proposed=text,
            value_key=value_key(text),
            outcome=CustomValueReview.Outcome.KEPT,
            final_name=text,
            reviewed_by=by,
        )
        _notice(club, character, kind_slug, text, text, "kept")
    return review


def dismiss_features_prompt(club, kind_slug, option):
    CustomValueReview.objects.for_club(club).filter(
        kind=kind_slug,
        outcome=CustomValueReview.Outcome.ADDED,
        **{_REVIEW_FK[kind_slug]: option},
    ).update(prompt_dismissed=True)


def review_states(character):
    """Return ``pending``, ``kept`` or None for each custom value on a sheet."""
    kept = set(
        CustomValueReview.objects.for_club(character.club)
        .filter(character=character, outcome=CustomValueReview.Outcome.KEPT)
        .values_list("kind", "value_key")
    )
    states = {}
    for slug, kind in KINDS.items():
        text = getattr(character, kind.character_text_field)
        key = value_key(text)
        if getattr(character, kind.character_fk_field + "_id") or not key:
            state = None
        else:
            state = "kept" if (slug, key) in kept else "pending"
        states[_SHEET_KEYS[slug]] = state
    return states
