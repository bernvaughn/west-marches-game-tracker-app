"""Backgrounds that hold no rules data, for the pickers.

A background with no active feature for the club's edition gives a character nothing
on the sheet. The pickers label it and say what the player gets instead.
"""

from django.db.models import Exists, OuterRef

from character_options.editions import club_edition, edition_q
from character_options.models import Background, OptionFeature
from items.sheet_columns import format_gp
from starting_equipment.magic import active_template
from starting_equipment.models import StartingEquipmentBackgroundEntry

NO_RULES_LABEL = "(no rules data)"
NO_RULES_LINE = "This background has no rules data here. Ask your GM what it grants."
PLAIN_LABEL = "(adds no bonuses)"
PLAIN_LINE = "This background adds no bonuses here. Ask your GM what it grants."


def no_rules_label(club_admin=False):
    """Return the label after a background name; only a club admin sees the data wording."""
    return NO_RULES_LABEL if club_admin else PLAIN_LABEL


def _gp_text(cp):
    return f"{cp // 100}" if cp % 100 == 0 else format_gp(cp)


def no_rules_notes(club, edition=None, club_admin=False):
    """Return {background name: line} for each active background with no active feature."""
    edition = edition or club_edition(club)
    has_feature = OptionFeature.objects.filter(
        edition_q(edition),
        background=OuterRef("pk"),
        is_active=True,
    )
    names = dict(
        Background.objects.for_club(club)
        .filter(is_active=True)
        .filter(edition_q(edition))
        .exclude(Exists(has_feature))
        .values_list("pk", "name")
    )
    if not names:
        return {}
    coins = {}
    template = active_template(club)
    if template is not None:
        entries = (
            StartingEquipmentBackgroundEntry.objects.filter(
                template=template, background_option__in=names, coins_cp__gt=0
            )
            .exclude(lines__isnull=False)
            .values_list("background_option", "coins_cp")
        )
        coins = dict(entries)
    line = NO_RULES_LINE if club_admin else PLAIN_LINE
    return {
        name: line + (f" You get {_gp_text(coins[pk])} GP." if pk in coins else "")
        for pk, name in names.items()
    }
