"""Receivers that run a sync after a rule trigger record is saved."""

from django.db import transaction
from django.db.models.signals import post_save


class _SyncCallback:
    def __init__(self, character_pk):
        self.achievement_character_pk = character_pk

    def __call__(self):
        from player_characters.models import Character

        from . import services

        character = (
            Character.objects.select_related("club", "owner")
            .filter(pk=self.achievement_character_pk)
            .first()
        )
        if character is not None:
            services.sync(character)


def schedule(character):
    """Queue one sync per character on the open transaction."""
    for entry in transaction.get_connection().run_on_commit:
        if getattr(entry[1], "achievement_character_pk", None) == character.pk:
            return
    transaction.on_commit(_SyncCallback(character.pk), robust=True)


def _character_created(sender, instance, created, raw=False, **kwargs):
    if not created or raw:
        return
    from .models import AchievementState
    from .rules import all_rules

    AchievementState.objects.get_or_create(
        character=instance, defaults={"known_rules": [r.key for r in all_rules()]}
    )


def _make_receiver(path):
    attrs = [a for a in path.split(".") if a]

    def receiver(sender, instance, raw=False, **kwargs):
        if raw:
            return
        target = instance
        for attr in attrs:
            target = getattr(target, attr, None)
            if target is None:
                return
        schedule(target)

    return receiver


def connect():
    from .rules import all_rules

    post_save.connect(
        _character_created,
        sender="player_characters.Character",
        dispatch_uid="achievements_character_created",
        weak=False,
    )
    seen = set()
    for rule in all_rules():
        for label, path in rule.triggers:
            if (label, path) in seen:
                continue
            seen.add((label, path))
            post_save.connect(
                _make_receiver(path),
                sender=label,
                dispatch_uid=f"achievements:{label}:{path}",
                weak=False,
            )
