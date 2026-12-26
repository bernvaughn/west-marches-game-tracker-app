"""Demo data for play_tracker: Tilda has one play copy with notes and a condition."""

from accounts.models import Membership
from player_characters.models import Character

from .models import PlayCopy
from .start import start_play_copy


def seed(club):
    """Start one play copy for Tilda. Skipped when she has any copy, deleted ones too."""
    tilda = Character.objects.filter(club=club, name="Tilda Brightwater").first()
    if tilda is None or PlayCopy.objects.filter(character=tilda).exists():
        return
    owner = Membership.objects.filter(pk=tilda.owner_id).first()
    copy = start_play_copy(tilda, by=owner)
    copy.notes = "Owe Brother Aldous two candles."
    copy.conditions = ["Blessed"]
    copy.save(update_fields=["notes", "conditions"])
