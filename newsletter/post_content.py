"""Post-issue content builder (real implementation)."""

from play_sessions.tables import table_recaps

from .core import to_club_local
from .document import apply_selection, empty_document, item, section


def achievement_items(club, start_date):
    """Return items for achievements earned on the club-local day (not backfilled)."""
    from achievements.models import CharacterAchievement

    rows = (
        CharacterAchievement.objects.for_club(club)
        .filter(backfilled=False, earned_on=start_date)
        .select_related("character")
        .order_by("character__name", "pk")
    )
    items = []
    for row in rows:
        title = row.display_title
        detail = f"{row.character.name} earned {title}"
        if row.note:
            detail += f": {row.note}"
        items.append(item(f"achievement:{row.pk}", title, detail))
    return items


def build(issue):
    """Return the post document for the issue, including recap, deaths, awards, and custom lines."""
    # Get session and club
    session = issue.session
    club = session.club

    # Compute club-local start day (date)
    starts_at_local = to_club_local(club, session.starts_at)
    start_date = starts_at_local.date()

    # Build empty document
    doc = empty_document(issue, "post")

    # Set recap to the session's recap
    doc["recap"] = session.recap
    doc["recaps"] = table_recaps(session)

    # Build death items
    death_items = []
    from django.db.models import Prefetch

    from player_characters.classes import prefetch_classes
    from player_characters.models import Character, CharacterStatusChange

    # Filter CharacterStatusChange: kind = DIED, date = start_date, club = session.club
    cs_changes = (
        CharacterStatusChange.objects.filter(
            kind=CharacterStatusChange.Kind.DIED,
            date=start_date,
            character__club=club,
        )
        .order_by("-at")
        .prefetch_related(Prefetch("character", queryset=prefetch_classes(Character.objects.all())))
    )
    for cs in cs_changes:
        character = cs.character
        char_class = character.class_summary or "Unknown"
        detail = f"Level {character.level} {char_class}: {cs.note}"
        death_items.append(
            item(
                f"death:{cs.pk}",
                character.name,
                detail,
            )
        )

    # Build award items
    award_items = []
    from items.rarity import Rarity
    from ledger.models import LedgerEntry, LedgerLine

    # Get PKs of entries that have been reversed (i.e., have reversals)
    reversed_entry_pks = set(
        LedgerEntry.objects.filter(
            kind=LedgerEntry.Kind.AWARD,
            date=start_date,
            club=club,
            reversals__isnull=False,
        ).values_list("pk", flat=True)
    )

    # Now get award lines that are NOT from reversed entries and have rarity RARE or above
    award_lines = (
        LedgerLine.objects.filter(
            entry__kind=LedgerEntry.Kind.AWARD,
            entry__date=start_date,
            entry__club=club,
        )
        .exclude(entry__pk__in=reversed_entry_pks)
        .filter(item__rarity__in=[Rarity.RARE, Rarity.VERY_RARE, Rarity.LEGENDARY])
        .select_related("entry__character", "item")
    )
    for ll in award_lines:
        # Get the item (if any) and the recipient character
        item_obj = ll.item
        recipient = ll.entry.character
        # Format detail: "Recipient received quantity x item_name"
        if item_obj:
            detail = f"{recipient.name} received {ll.quantity} {item_obj.name}"
        else:
            detail = f"{recipient.name} received {ll.quantity}"
        award_items.append(
            item(
                f"award:{ll.pk}",
                item_obj.name if item_obj else "Unknown item",
                detail,
            )
        )

    # Add sections
    doc["sections"].append(section("deaths", "The fallen", death_items))
    doc["sections"].append(section("awards", "Notable awards", award_items))
    doc["sections"].append(
        section("achievements", "Achievements", achievement_items(club, start_date))
    )

    # Apply selection (drops and custom lines)
    doc = apply_selection(doc, issue.selection)

    return doc
