"""Demo data for character_ac: Borin wears Chain Mail and a Shield and works his AC out."""

from accounts.models import Membership
from items.models import Item
from ledger import demo as ledger_demo
from ledger.models import LedgerEntry
from ledger.services import Line, record
from player_characters.models import Character

from . import method
from .models import AcChange, CharacterAc, WornItem

ARMOR_NOTE = "Demo armor"
WORN_ROLES = (("Chain Mail", "armor"), ("Shield", "shield"))


def seed(club):
    """Give Borin armor, mark it as worn and switch him to worked out AC.

    Each step is skipped when it is done, so a second run changes nothing.
    """
    ledger_demo.seed(club)
    borin = Character.objects.filter(club=club, name="Borin Stonefist").first()
    if borin is None:
        return
    items = {i.name: i for i in Item.objects.filter(club=club, name__in=dict(WORN_ROLES))}
    if len(items) < len(WORN_ROLES):
        return
    gm = Membership.objects.get(club=club, user__email="gm@example.com")
    if not LedgerEntry.objects.filter(character=borin, note=ARMOR_NOTE).exists():
        record(
            borin,
            "award",
            [Line(items[name], 1) for name, _role in WORN_ROLES],
            note=ARMOR_NOTE,
            actor=gm.user,
        )
    by = borin.owner
    for name, role in WORN_ROLES:
        _mark, created = WornItem.objects.get_or_create(
            character=borin, item=items[name], defaults={"role": role, "by": by}
        )
        if created:
            AcChange.objects.create(
                character=borin, kind=AcChange.Kind.WORN, item=items[name], role=role, by=by
            )
    if not CharacterAc.objects.filter(character=borin, method=CharacterAc.Method.WORKED).exists():
        method.switch(borin, CharacterAc.Method.WORKED, by)
