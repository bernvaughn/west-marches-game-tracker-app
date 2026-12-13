"""Sheet section context for pets (P7 owns this after the contract)."""

from pets.models import Pet


def sheet_context(request, character):
    """Return context for the pets sheet section, or None to skip.

    Returns ``None`` when the character has no owned pets (no panel).
    Otherwise returns ``{"pet": <active Pet or None>}`` so the panel shows
    the active pet's symbol, name, kind and boon, or a "No active pet"
    prompt when none is active. Sold and removed pets do not count as
    "owned".
    """
    club = getattr(request, "club", None)
    owned = Pet.objects.for_club(club).filter(character=character, status="owned")
    if not owned.exists():
        return None
    return {"pet": owned.filter(is_active=True).first()}
