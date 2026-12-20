"""Plain helpers that make casters, feature uses, potions and play copies. Not pytest fixtures."""

from accounts.models import Membership
from character_options.models import OptionFeature
from items.magic_types import MagicType
from items.models import Item
from ledger.models import LedgerEntry, LedgerLine
from play_tracker.models import PlayCopy
from play_tracker.state import full_state
from play_tracker.tracker import snapshot, tracker_for
from spells.tests import factories as spell_factories

RECHARGES = ("short", "long", "short_or_long", "short_one", "dawn", "")


def wizard(club, owner, level=5, edition="2024"):
    """A Wizard (hit die 8) of the given level with the SRD slot table."""
    cls = spell_factories.wizard_class(club, edition)
    return spell_factories.caster(club, owner, [(cls, level)], intelligence=16)


def warlock(club, owner, level=3, edition="2024"):
    """A Warlock with Pact Magic."""
    cls = spell_factories.warlock_class(club, edition)
    return spell_factories.caster(club, owner, [(cls, level)], charisma=16)


def feature_with_uses(character, recharge, *, count=2, name=None):
    """Add a class feature with fixed uses and the given recharge to a character's class."""
    return OptionFeature.objects.create(
        club=character.club,
        character_class=character.class_option,
        name=name or f"Feature {recharge or 'none'}",
        level=1,
        edition=character.rules_edition,
        uses_kind="fixed",
        uses_count=count,
        recharge=recharge,
    )


def features_for_each_recharge(character):
    """One feature with uses for each recharge, in the order of RECHARGES."""
    return [feature_with_uses(character, r) for r in RECHARGES]


def potion(club, character, quantity=2, name="Potion of Healing"):
    """Give a character some of a potion. Return the item."""
    item = Item.objects.create(club=club, name=name, value_cp=5000, magic_type=MagicType.POTION)
    entry = LedgerEntry.objects.create(
        club=club, character=character, kind=LedgerEntry.Kind.AWARD, note="Test potion"
    )
    LedgerLine.objects.create(entry=entry, item=item, quantity=quantity)
    return item


def make_play_copy(character, *, by=None, name=""):
    """Start a play copy of a character from today's tracker."""
    tracker = tracker_for(character)
    snap = snapshot(tracker)
    if by is None:
        by = Membership.objects.filter(pk=character.owner_id).first()
    return PlayCopy.objects.create(
        character=character, name=name, snapshot=snap, state=full_state(snap), started_by=by
    )
