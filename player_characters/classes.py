"""Class levels of a character: the one place that reads and writes them.

The first class stays on ``Character.class_option`` and ``Character.char_class``.
Added classes live in ``CharacterAddedClass``. The first class level is
``Character.level`` minus the added levels, so the sum always matches.

This module is the only writer of ``CharacterAddedClass`` and
``CharacterLevelChange``. Other code calls it and never writes those tables.
"""

from dataclasses import dataclass

from django.db import transaction
from django.db.models import Prefetch

from accounts.features import feature_enabled
from core import request_memo

from .models import Character, CharacterAddedClass, CharacterLevelChange

MAX_LEVEL = 20


class ClassLevelError(Exception):
    """A class level change breaks a rule. ``str(error)`` is the message."""

    @property
    def message(self):
        return str(self)


@dataclass(frozen=True)
class ClassRow:
    """One class of a character.

    ``character_class`` is None for a custom first class (text only).
    ``level`` is None when the character has no level. In
    ``level_up_choices`` it is the current level in that class, 0 for a new one.
    """

    character_class: object
    name: str
    level: int | None
    is_first: bool


@dataclass(frozen=True)
class EditSnapshot:
    level: int | None
    class_option_id: int | None
    char_class: str
    summary: str
    levels: dict | None = None


_LEVEL_HOOKS = []


def register_level_hook(fn):
    """Register ``fn(character, *, before, after, by, row)``, called after a level change.

    ``before`` and ``after`` map a class pk (None for a custom first class) to its level.
    The hook runs in the same transaction as the change. A repeat registration is ignored.
    """
    if fn not in _LEVEL_HOOKS:
        _LEVEL_HOOKS.append(fn)


def _level_map(character, added):
    """Return {class pk or None: level} of the character, or {} with no first class."""
    if not _has_first_class(character):
        return {}
    levels = {character.class_option_id: (character.level or 1) - sum(a.levels for a in added)}
    levels.update({a.character_class_id: a.levels for a in added})
    return levels


def _run_hooks(character, before, after, by, row):
    for fn in list(_LEVEL_HOOKS):
        fn(character, before=before, after=after, by=by, row=row)


def _added(character):
    """Added classes in position order (uses the prefetch cache when present)."""
    return list(character.added_classes.all())


def _added_memo(character):
    """Added classes, read once per GET request. Write paths use `_added`."""
    if character.pk is None:
        return tuple(_added(character))
    key = ("classes._added", character.pk)
    return request_memo.memo(key, lambda: tuple(_added(character)))


def _has_first_class(character):
    return bool(character.char_class) or character.class_option_id is not None


def class_rows(character):
    """Return the character's classes, first class first."""
    if not _has_first_class(character):
        return []
    added = _added_memo(character)
    first_level = None
    if character.level is not None:
        first_level = character.level - sum(a.levels for a in added)
    rows = [ClassRow(character.class_option, character.char_class, first_level, True)]
    rows.extend(ClassRow(a.character_class, a.character_class.name, a.levels, False) for a in added)
    return rows


def class_summary(character):
    """Return ``Fighter 3 / Wizard 2``, or ``char_class`` with no added class."""
    if not _added_memo(character):
        return character.char_class
    return " / ".join(f"{r.name} {r.level}" for r in class_rows(character))


def _subclass_picks(character):
    """Subclass picks of the character (uses the prefetch when present)."""
    picks = getattr(character, "_subclass_picks", None)
    if picks is not None:
        return picks
    if character.pk is None:
        return ()
    from character_build.models import CharacterChoice

    def load():
        return tuple(
            CharacterChoice.objects.filter(character=character, subclass__isnull=False)
            .select_related("subclass")
            .order_by("chosen_at", "pk")
        )

    return request_memo.memo(("classes._subclass_picks", character.pk), load)


def class_summary_with_subclass(character):
    """Return the class text with each subclass in brackets after its class.

    Same as ``class_summary`` when no subclass is picked.
    """
    plain = class_summary(character)
    if not plain:
        return plain
    newest = {}
    for pick in sorted(_subclass_picks(character), key=lambda p: (p.chosen_at, p.pk)):
        newest[pick.subclass.character_class_id] = pick.subclass.name
    if not newest:
        return plain
    rows = class_rows(character)
    multi = len(rows) > 1

    def text(row):
        name = newest.get(row.character_class.pk) if row.character_class is not None else None
        label = f"{row.name} {row.level}" if multi else row.name
        return f"{label} ({name})" if name else label

    return " / ".join(text(r) for r in rows)


def prefetch_classes(queryset):
    """Load the data ``class_rows`` needs in a fixed number of queries."""
    from character_build.models import CharacterChoice

    return queryset.select_related("class_option").prefetch_related(
        Prefetch(
            "added_classes",
            queryset=CharacterAddedClass.objects.select_related("character_class"),
        ),
        Prefetch(
            "build_choices",
            queryset=CharacterChoice.objects.filter(subclass__isnull=False).select_related(
                "subclass"
            ),
            to_attr="_subclass_picks",
        ),
    )


def multiclassing_enabled(club):
    return feature_enabled(club, "multiclassing")


def level_up_choices(character):
    """Return the classes a level can go into, as ``ClassRow`` items.

    The first class comes first. Added classes always stay (even archived).
    Other active classes of the club appear only when the club switch is on
    and the character has a first class and a level.
    """
    rows = class_rows(character)
    if not rows:
        return []
    choices = list(rows)
    if character.level is None or not multiclassing_enabled(character.club):
        return choices
    from character_options.models import CharacterClass

    taken = {r.character_class.pk for r in rows if r.character_class is not None}
    others = CharacterClass.objects.filter(club=character.club, is_active=True).exclude(
        pk__in=taken
    )
    choices.extend(ClassRow(c, c.name, 0, False) for c in others)
    return choices


def _lock(character):
    return (
        Character.objects.select_for_update()
        .select_related("club", "class_option")
        .get(pk=character.pk)
    )


def _history(locked, kind, *, before, by, note="", character_class=None, class_name=""):
    return CharacterLevelChange.objects.create(
        character=locked,
        kind=kind,
        character_class=character_class,
        class_name=class_name,
        total_before=before[0],
        total_after=locked.level,
        classes_before=before[1],
        classes_after=class_summary(locked),
        by=by,
        note=note,
    )


def _state(locked):
    return (locked.level, class_summary(locked))


def level_up(character, *, to_level, classes, by):
    """Raise the level to ``to_level``, one entry in ``classes`` per new level.

    An entry is None (first class) or a ``CharacterClass``. Returns the history row.
    """
    with transaction.atomic():
        locked = _lock(character)
        if locked.level is None:
            raise ClassLevelError("Set a level before leveling up.")
        if not isinstance(to_level, int) or not locked.level < to_level <= MAX_LEVEL:
            raise ClassLevelError(f"The new level must be from {locked.level + 1} to {MAX_LEVEL}.")
        if len(classes) != to_level - locked.level:
            raise ClassLevelError("Choose a class for every new level.")
        allowed = {
            None if r.is_first else r.character_class.pk: r for r in level_up_choices(locked)
        }
        if not allowed:
            # A character with no class: the level goes to no class.
            allowed = {None: ClassRow(None, "", locked.level, True)}
        added = {a.character_class_id: a for a in _added(locked)}
        position = max([a.position for a in added.values()], default=0)
        before = _state(locked)
        before_levels = _level_map(locked, _added(locked))
        names = set()
        gained = None
        for entry in classes:
            key = None if entry is None else getattr(entry, "pk", entry)
            if key not in allowed:
                raise ClassLevelError("That class is not available for this level.")
            row = allowed[key]
            names.add(key)
            gained = row
            if key is None:
                continue
            if key in added:
                added[key].levels += 1
                added[key].save(update_fields=["levels"])
            else:
                position += 1
                added[key] = CharacterAddedClass.objects.create(
                    character=locked,
                    character_class=row.character_class,
                    levels=1,
                    position=position,
                )
        if locked.starting_level is None:
            locked.starting_level = locked.level
        locked.level = to_level
        locked.save(update_fields=["level", "starting_level"])
        locked.__dict__.pop("_prefetched_objects_cache", None)
        row = _history(
            locked,
            CharacterLevelChange.Kind.LEVEL_UP,
            before=before,
            by=by,
            character_class=gained.character_class if len(names) == 1 else None,
            class_name=gained.name if len(names) == 1 else "",
        )
        _run_hooks(locked, before_levels, _level_map(locked, _added(locked)), by, row)
    character.level = to_level
    character.starting_level = locked.starting_level
    character.__dict__.pop("_prefetched_objects_cache", None)
    return row


def set_class_levels(character, levels, *, by, note=""):
    """Set class levels. ``levels`` maps None (first class) or a class pk to a level.

    Keys that are not given keep their level. An added class set to 0 is removed.
    Returns the history row, or None when nothing changed.
    """
    with transaction.atomic():
        locked = _lock(character)
        if not _has_first_class(locked) or locked.level is None:
            raise ClassLevelError("Set a class and a level first.")
        added = {a.character_class_id: a for a in _added(locked)}
        added_sum = sum(a.levels for a in added.values())
        new_first = locked.level - added_sum
        new_added = {pk: a.levels for pk, a in added.items()}
        new_classes = {}
        for key, value in levels.items():
            if not isinstance(value, int) or value < 0 or value > MAX_LEVEL:
                raise ClassLevelError(f"A class level must be from 0 to {MAX_LEVEL}.")
            if key is None:
                new_first = value
            elif key in added:
                new_added[key] = value
            else:
                new_classes[key] = value
        if new_classes:
            from character_options.models import CharacterClass

            if not multiclassing_enabled(locked.club):
                raise ClassLevelError("This club has turned multiclassing off.")
            found = {
                c.pk: c
                for c in CharacterClass.objects.filter(
                    club=locked.club, is_active=True, pk__in=new_classes
                )
            }
            for pk, value in new_classes.items():
                if pk not in found or pk == locked.class_option_id:
                    raise ClassLevelError("That class cannot be added.")
                if value:
                    new_added[pk] = value
        if new_first < 1:
            raise ClassLevelError("The first class needs at least 1 level.")
        total = new_first + sum(new_added.values())
        if not 1 <= total <= MAX_LEVEL:
            raise ClassLevelError(f"The total level must be from 1 to {MAX_LEVEL}.")
        before = _state(locked)
        before_levels = _level_map(locked, _added(locked))
        position = max([a.position for a in added.values()], default=0)
        changed = new_first != locked.level - added_sum
        for pk, value in new_added.items():
            if pk in added:
                if value == 0:
                    added[pk].delete()
                    changed = True
                elif value != added[pk].levels:
                    added[pk].levels = value
                    added[pk].save(update_fields=["levels"])
                    changed = True
            elif value:
                position += 1
                CharacterAddedClass.objects.create(
                    character=locked,
                    character_class=found[pk],
                    levels=value,
                    position=position,
                )
                changed = True
        if not changed:
            return None
        locked.level = total
        locked.save(update_fields=["level"])
        locked.__dict__.pop("_prefetched_objects_cache", None)
        row = _history(
            locked, CharacterLevelChange.Kind.CORRECTED, before=before, by=by, note=note[:200]
        )
        _run_hooks(locked, before_levels, _level_map(locked, _added(locked)), by, row)
    character.level = total
    character.__dict__.pop("_prefetched_objects_cache", None)
    return row


def check_edit(character, new_level, new_first_class, new_class_name=""):
    """Return error messages for an edit that breaks added classes.

    ``new_first_class`` is a ``CharacterClass`` or None. Returns [] when the
    character has no added classes.
    """
    added = _added(character)
    if not added:
        return []
    hint = " Change class levels on the Classes page."
    if new_level is None:
        return ["A character with more than one class needs a level." + hint]
    if new_first_class is None and not new_class_name:
        return ["A character with more than one class needs a first class." + hint]
    errors = []
    if new_first_class is not None and any(
        a.character_class_id == new_first_class.pk for a in added
    ):
        errors.append("That class is already one of the added classes." + hint)
    if new_level - sum(a.levels for a in added) < 1:
        errors.append("The level is too low for the added classes." + hint)
    return errors


def edit_snapshot(character):
    """Take this before a form validates: a ModelForm changes the instance."""
    return EditSnapshot(
        character.level,
        character.class_option_id,
        character.char_class,
        class_summary(character),
        _snapshot_levels(character),
    )


def _snapshot_levels(character):
    if character.pk is None:
        return {}
    return _level_map(character, _added_memo(character))


def record_edit(character, before, *, by):
    """Write one ``edited`` row when the level or first class changed."""
    if (
        before.level == character.level
        and before.class_option_id == character.class_option_id
        and before.char_class == character.char_class
    ):
        return None
    with transaction.atomic():
        row = CharacterLevelChange.objects.create(
            character=character,
            kind=CharacterLevelChange.Kind.EDITED,
            character_class=character.class_option,
            class_name=character.char_class,
            total_before=before.level,
            total_after=character.level,
            classes_before=before.summary,
            classes_after=class_summary(character),
            by=by,
        )
        _run_hooks(
            character,
            before.levels or {},
            _level_map(character, _added(character)),
            by,
            row,
        )
    return row
