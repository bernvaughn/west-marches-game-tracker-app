"""Services for character options: seeding, matching, and admin operations."""

from django.db import transaction
from django.db.models import Count, Max, Q, Value

from character_options.background_prompts import prompt_text
from character_options.defaults import (
    BACKGROUND_SUMMARIES,
    CLASS_SUMMARIES,
    DEFAULT_BACKGROUNDS,
    DEFAULT_CLASSES,
    DEFAULT_SPECIES,
    SPECIES_EDITIONS,
    SPECIES_SUMMARIES,
    SRD_BACKGROUNDS,
    SRD_CLASSES,
    SRD_SPECIES,
)
from character_options.editions import edition_q
from character_options.kinds import KINDS
from character_options.models import (
    PROMPT_FIELDS,
    Background,
    CharacterClass,
    Feat,
    FeatureOption,
    OptionFeature,
    Species,
    Subclass,
)
from player_characters.models import Character


def seed_default_options(club):
    """Create default species, classes, and backgrounds for a club.

    Idempotent: existing records (by case-insensitive name) are never modified.
    An admin may have renamed, archived, or reordered them — we respect that.

    Args:
        club: An accounts.Club instance.

    Returns:
        dict: Counts of created records per kind, e.g.
            {"species": 11, "classes": 12, "backgrounds": 16}
    """
    created_counts = {}

    for model, defaults, key, srd_names, summaries in [
        (Species, DEFAULT_SPECIES, "species", SRD_SPECIES, SPECIES_SUMMARIES),
        (CharacterClass, DEFAULT_CLASSES, "classes", SRD_CLASSES, CLASS_SUMMARIES),
        (Background, DEFAULT_BACKGROUNDS, "backgrounds", SRD_BACKGROUNDS, BACKGROUND_SUMMARIES),
    ]:

        def extra(name, model=model, srd_names=srd_names, summaries=summaries):
            fields = {"is_srd": name in srd_names, "summary": summaries.get(name, "")}
            if model is Species:
                fields["edition"] = SPECIES_EDITIONS.get(name, "")
            elif model is Background:
                for field, column in PROMPT_FIELDS.items():
                    fields[column] = prompt_text(name, field)
            return fields

        # Find existing names case-insensitively
        existing_names = set(model.objects.for_club(club).values_list("name", flat=True))
        existing_lower = {n.lower() for n in existing_names}

        # Build only the missing ones
        to_create = [
            model(club=club, name=name, sort_order=idx * 10, **extra(name))
            for idx, name in enumerate(defaults)
            if name.lower() not in existing_lower
        ]

        if to_create:
            model.objects.bulk_create(to_create)
        created_counts[key] = len(to_create)

    return created_counts


def match_option(club, model, text):
    """Match a club-scoped option by trimmed, case-insensitive name.

    Includes archived (is_active=False) records, because matching is about
    identity and archived records stay valid on existing characters.

    Args:
        club: An accounts.Club instance.
        model: One of Species, CharacterClass, Background.
        text: The input text to match.

    Returns:
        The matching model instance, or None if text is empty/whitespace
        or no match is found in this club.
    """
    if not text or not text.strip():
        return None
    cleaned = text.strip()
    from character_options.editions import club_edition, prefer_edition

    qs = model.objects.for_club(club).filter(name__iexact=cleaned)
    return prefer_edition(qs, club_edition(club))


# --- Admin services ---


def active_options(club, model, edition=None):
    """Return active records for a club, ordered by sort_order then name.

    Pickers (character form, equipment entries) should use this.

    Args:
        club: An accounts.Club instance.
        model: One of Species, CharacterClass, Background.

    Returns:
        QuerySet of active records.
    """
    qs = model.objects.for_club(club).filter(is_active=True)
    if edition:
        qs = qs.filter(edition_q(edition))
    return qs.order_by("sort_order", "name")


def annotate_usage(qs, kind_slug):
    """Annotate a queryset with character_count and entry_count.

    Args:
        qs: QuerySet of option records (Species, CharacterClass, or Background).
        kind_slug: One of 'species', 'classes', 'backgrounds'.

    Returns:
        QuerySet annotated with character_count and entry_count.
    """
    kind = KINDS[kind_slug]
    annotations = {
        "character_count": Count(
            kind.character_reverse_field,
            filter=Q(**{f"{kind.character_reverse_field}__isnull": False}),
            distinct=True,
        ),
    }
    if kind.entry_model:
        annotations["entry_count"] = Count(
            kind.entry_reverse_field,
            filter=Q(**{f"{kind.entry_reverse_field}__isnull": False}),
            distinct=True,
        )
    else:
        annotations["entry_count"] = Value(0)
    return qs.annotate(**annotations)


def usage(kind_slug, option):
    """Return (character_count, entry_count) for a single option.

    Args:
        kind_slug: One of 'species', 'classes', 'backgrounds'.
        option: An instance of the option model.

    Returns:
        Tuple of (character_count, entry_count).
    """
    qs = annotate_usage(option.__class__.objects.filter(pk=option.pk), kind_slug)
    result = qs.first()
    return result.character_count, result.entry_count


def pick_filters(obj):
    """Return (pick_q, history_q) that match the picks tied to a content object.

    Either value is None when it does not apply. Both are None for an unknown type.
    """
    if isinstance(obj, CharacterClass):
        pick_q = Q(feature__character_class=obj) | Q(feature__subclass__character_class=obj)
        pick_q |= Q(subclass__character_class=obj)
        history_q = Q(feature__character_class=obj) | Q(feature__subclass__character_class=obj)
    elif isinstance(obj, Subclass):
        pick_q = Q(feature__subclass=obj) | Q(subclass=obj)
        history_q = Q(feature__subclass=obj)
    elif isinstance(obj, Feat):
        pick_q = Q(feat=obj)
        history_q = None
    elif isinstance(obj, OptionFeature):
        pick_q = history_q = Q(feature=obj)
    elif isinstance(obj, FeatureOption):
        pick_q = Q(option=obj)
        history_q = None
    elif isinstance(obj, Species):
        pick_q = history_q = Q(feature__species=obj)
    elif isinstance(obj, Background):
        pick_q = history_q = Q(feature__background=obj)
    else:
        return None, None
    return pick_q, history_q


def pick_usage(obj):
    """Return (picks, history) counts of recorded picks tied to a content object.

    Works for Species, CharacterClass, Background, Subclass, Feat, OptionFeature
    and FeatureOption. Picks and history rows both block a delete.
    """
    from character_build.models import CharacterChoice, CharacterChoiceChange

    pick_q, history_q = pick_filters(obj)
    if pick_q is None:
        return 0, 0
    picks = CharacterChoice.objects.filter(pick_q).count()
    history = CharacterChoiceChange.objects.filter(history_q).count() if history_q else 0
    return picks, history


def delete_blockers(kind_slug, option):
    """Check if an option can be deleted.

    Returns a message string if blocked, or None if it can be deleted.

    Args:
        kind_slug: One of 'species', 'classes', 'backgrounds'.
        option: An instance of the option model.

    Returns:
        Blocking message string, or None.
    """
    char_count, entry_count = usage(kind_slug, option)
    parts = []
    if char_count:
        parts.append(f"{char_count} character{'s' if char_count != 1 else ''}")
    if entry_count:
        parts.append(f"{entry_count} starting equipment entr{'y' if entry_count == 1 else 'ies'}")
    picks, history = pick_usage(option)
    if picks:
        parts.append(f"{picks} recorded pick{'s' if picks != 1 else ''}")
    elif history:
        parts.append("pick history")
    added = getattr(option, "added_to_characters", None)
    if added is not None:
        n = added.values("character").distinct().count()
        if n:
            parts.append(f"{n} multiclass character{'s' if n != 1 else ''}")
    if parts:
        return f"Used by {', '.join(parts)}. Archive it instead."
    return None


@transaction.atomic
def rename_option(kind_slug, option, new_name):
    """Rename an option and update linked display text.

    Updates the option name, then updates the text snapshot on linked
    Character rows and starting equipment entries (the text fields
    always hold the display name; matching is by FK only).

    Args:
        kind_slug: One of 'species', 'classes', 'backgrounds'.
        option: An instance of the option model.
        new_name: The new name (already validated as unique).

    Returns:
        The updated option instance.
    """
    kind = KINDS[kind_slug]
    old_name = option.name
    if old_name == new_name:
        return option

    option.name = new_name
    option.save(update_fields=["name"])

    # Update Character text field (filter by forward FK on Character).
    # Starting equipment entries no longer store a text snapshot: matching is
    # by FK only, so nothing to update there.
    Character.objects.filter(**{kind.character_fk_field: option}).update(
        **{kind.character_text_field: new_name}
    )

    return option


def content_delete_blocker(obj):
    """Return why a subclass or feat cannot be deleted, or None."""
    picks, history = pick_usage(obj)
    if picks:
        return f"Used by {picks} recorded pick{'s' if picks != 1 else ''}. Archive it instead."
    if history:
        return "Used by pick history. Archive it instead."
    return None


def move_option(option, direction, queryset=None):
    """Move an option up or down in the club's ordering.

    Renumbers all records of that kind in the club to 10, 20, 30...
    in current order, then swaps with the neighbour.

    Args:
        option: The option instance to move.
        direction: 'up' or 'down'.
        queryset: Optional club-scoped queryset to order within (for example
            one class's subclasses). Defaults to all of the club's records.

    Returns:
        The moved option instance (with updated sort_order).
    """
    model = option.__class__
    club = option.club
    # Get all records for this club and kind, ordered
    if queryset is None:
        queryset = model.objects.for_club(club)
    records = list(queryset.order_by("sort_order", "name"))
    # Renumber to 10, 20, 30...
    for idx, rec in enumerate(records):
        rec.sort_order = (idx + 1) * 10
    model.objects.bulk_update(records, ["sort_order"])

    # Find the option again (now renumbered) and swap
    records = list(queryset.order_by("sort_order", "name"))
    current_idx = next(i for i, r in enumerate(records) if r.pk == option.pk)

    if direction == "up" and current_idx > 0:
        target_idx = current_idx - 1
    elif direction == "down" and current_idx < len(records) - 1:
        target_idx = current_idx + 1
    else:
        return option  # No-op at boundaries

    # Swap sort_order values
    records[current_idx].sort_order, records[target_idx].sort_order = (
        records[target_idx].sort_order,
        records[current_idx].sort_order,
    )
    model.objects.bulk_update([records[current_idx], records[target_idx]], ["sort_order"])
    option.refresh_from_db()
    return option


def create_option(kind_slug, club, name, edition="", summary=""):
    """Create a new option with sort_order = max + 10.

    Args:
        kind_slug: One of 'species', 'classes', 'backgrounds'.
        club: An accounts.Club instance.
        name: The option name (already validated).
        edition: Rules edition tag; empty means both editions.
        summary: The plain line for a new player.

    Returns:
        The created option instance.
    """
    kind = KINDS[kind_slug]
    with transaction.atomic():
        max_order = (
            kind.model.objects.for_club(club).aggregate(max_order=Max("sort_order"))["max_order"]
            or 0
        )
        option = kind.model.objects.create(
            club=club,
            name=name,
            edition=edition,
            summary=summary,
            sort_order=max_order + 10,
        )
        if kind_slug == "classes":
            ensure_subclass_choice(option)
    return option


SUBCLASS_CHOICE_LEVEL = 3


def ensure_subclass_choice(character_class):
    """Add the "<Class> Subclass" feature to a class that has no subclass choice.

    Does nothing when the class has any subclass-choice feature, active or not, so a
    renamed, moved or turned-off choice is never added again.

    Returns:
        The new OptionFeature, or None when nothing was added.
    """
    features = OptionFeature.objects.filter(character_class=character_class)
    if features.filter(choice_kind="subclass").exists():
        return None
    name = f"{character_class.name} Subclass"
    if features.filter(name__iexact=name, edition=character_class.edition).exists():
        return None
    top = features.aggregate(top=Max("sort_order"))["top"] or 0
    return OptionFeature.objects.create(
        club=character_class.club,
        character_class=character_class,
        name=name,
        level=SUBCLASS_CHOICE_LEVEL,
        choice_kind="subclass",
        choice_count=1,
        edition=character_class.edition,
        sort_order=top + 10,
    )


def subclass_choices_by_class(club, features):
    """Return {class id: [active Subclass, ...]} for the class features that choose a subclass.

    One query for all features. Use ``subclasses_for_feature`` to apply the edition rule.
    """
    class_ids = {
        f.character_class_id
        for f in features
        if f.choice_kind == "subclass" and f.character_class_id
    }
    by_class = {}
    if class_ids:
        rows = Subclass.objects.for_club(club).filter(
            character_class_id__in=class_ids, is_active=True
        )
        for sub in rows.order_by("sort_order", "name", "id"):
            by_class.setdefault(sub.character_class_id, []).append(sub)
    return by_class


def subclasses_for_feature(feature, by_class):
    """Return the subclasses a subclass-choice feature offers, for the feature's edition."""
    if feature.choice_kind != "subclass" or not feature.character_class_id:
        return []
    subs = by_class.get(feature.character_class_id, [])
    if not feature.edition:
        return list(subs)
    return [s for s in subs if s.edition in ("", feature.edition)]
