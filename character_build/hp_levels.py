"""What a class level change does to hit point rows.

A custom first class has no pk, so it never gets rows.
"""

from .models import HitPointChange, HitPointLevel


def _removed(character, row, note, by):
    return HitPointChange(
        character=character,
        character_class=row.character_class,
        class_name=row.character_class.name,
        class_level=row.class_level,
        action=HitPointChange.Action.REMOVED,
        old_method=row.method,
        old_value=row.value,
        note=note,
        by=by,
    )


def on_level_change(character, *, before, after, by, row):
    note = (row.note if row is not None else "")[
        : HitPointChange._meta.get_field("note").max_length
    ]
    existing = list(
        HitPointLevel.objects.filter(character=character).select_related("character_class")
    )
    history = []
    if character.max_hp is not None and not existing:
        from character_options.models import CharacterClass

        first = next(iter(before), None)
        classes = CharacterClass.objects.in_bulk([pk for pk in before if pk is not None])
        new_rows = []
        for pk, level in before.items():
            option = classes.get(pk)
            if option is None:
                continue
            for class_level in range(2 if pk == first else 1, level + 1):
                if class_level <= after.get(pk, 0):
                    new_rows.append(
                        HitPointLevel(
                            character=character,
                            character_class=option,
                            class_level=class_level,
                            method=HitPointLevel.Method.HAND,
                            die=option.hit_die,
                            by=by,
                        )
                    )
                else:
                    history.append(
                        _removed(
                            character,
                            HitPointLevel(
                                character_class=option,
                                class_level=class_level,
                                method=HitPointLevel.Method.HAND,
                            ),
                            note,
                            by,
                        )
                    )
        HitPointLevel.objects.bulk_create(new_rows)
    doomed = [r for r in existing if r.class_level > after.get(r.character_class_id, 0)]
    history.extend(_removed(character, r, note, by) for r in doomed)
    if history:
        HitPointChange.objects.bulk_create(history)
    if doomed:
        HitPointLevel.objects.filter(pk__in=[r.pk for r in doomed]).delete()
