"""Demo data for character_build: one pick made and one on the Waiting list."""

from accounts.models import Membership
from player_characters.models import Character

from . import hit_points, hp_choices
from .adjustments import set_adjustment
from .build import pending_choices
from .choices import allowed_values, defer_pick, record_pick
from .models import ProficiencyMark


def _pending(character, name):
    return next((s for s in pending_choices(character) if s.feature.name == name), None)


def seed(club):
    """Borin makes a Fighting Style pick. Aria puts her subclass pick on the Waiting list.

    A step is skipped when its slot is not pending, so a second run changes nothing.
    """
    borin = Character.objects.select_related("owner").filter(club=club, name="Borin Stonefist")
    borin = borin.first()
    aria = Character.objects.select_related("owner").filter(club=club, name="Aria Windrunner")
    aria = aria.first()
    if borin:
        slot = _pending(borin, "Fighting Style")
        values = allowed_values(borin, slot.feature, slot=slot.slot) if slot else []
        if values:
            record_pick(
                borin,
                slot.feature,
                slot.slot,
                values[0].value,
                "Holds the shield wall.",
                borin.owner,
            )
        slot = _pending(borin, "Fighter Subclass")
        values = allowed_values(borin, slot.feature, slot=slot.slot) if slot else []
        if values:
            record_pick(borin, slot.feature, slot.slot, values[0].value, "", borin.owner)
    if aria:
        slot = _pending(aria, "Ranger Subclass")
        if slot:
            defer_pick(aria, slot.feature, slot.slot, aria.owner)
    if aria:
        set_adjustment(aria, "passive_perception", "", 1, "Keen-eyed scout.", aria.owner)
    tilda = Character.objects.filter(club=club, name="Tilda Brightwater").first()
    if tilda:
        ProficiencyMark.objects.get_or_create(character=tilda, kind="skill", key="history")
    wren = Character.objects.filter(club=club, name="Wren Thistledown").first()
    gm = Membership.objects.filter(club=club, user__email="gm@example.com").first()
    if wren and gm and hit_points.has_hand_number(wren):
        picks = [
            (lv.character_class, lv.class_level, "fixed")
            for lv in hit_points.levels(wren)
            if lv.method == "hand" and not lv.first_level
        ]
        hp_choices.replace_hand(wren, picks, by=gm)
