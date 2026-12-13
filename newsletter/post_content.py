"""Post-issue content builder (real implementation)."""

from django.utils import timezone

from .core import to_club_local
from .document import empty_document, section, item, apply_selection
from .models import NewsletterIssue
from items.rarity import Rarity  # Import Rarity for filtering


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

    # Build death items
    death_items = []
    from player_characters.models import CharacterStatusChange

    # Filter CharacterStatusChange: kind = DIED, date = start_date, club = session.club
    cs_changes = CharacterStatusChange.objects.filter(
        kind=CharacterStatusChange.Kind.DIED,
        date=start_date,
        character__club=club,
    ).order_by("-at")
    for cs in cs_changes:
        character = cs.character
        char_class = character.char_class or "Unknown"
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
    from ledger.models import LedgerEntry, LedgerLine

    # Get reversed lines first
    reversed_lines = set()
    for line in LedgerLine.objects.filter(
        entry__kind=LedgerEntry.Kind.AWARD,
        entry__date=start_date,
        entry__club=club,
    ):
        if line.entry.reverses is not None:
            reversed_lines.add(line.pk)

    # Now get award lines that are not reversed and have rarity in (RARE, VERY_RARE, LEGENDARY)
    award_lines = (
        LedgerLine.objects.filter(
            entry__kind=LedgerEntry.Kind.AWARD,
            entry__date=start_date,
            entry__club=club,
        )
        .exclude(pk__in=reversed_lines)
        .filter(item__rarity__in=[Rarity.RARE, Rarity.VERY_RARE, Rarity.LEGENDARY])
    )
    for ll in award_lines:
        # Get the item (if any) and the recipient character
        item_obj = ll.item
        recipient = ll.character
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

    # Apply selection (drops and custom lines)
    doc = apply_selection(doc, issue.selection)

    return doc
