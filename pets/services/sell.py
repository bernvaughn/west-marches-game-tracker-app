"""Service for selling a pet."""

from django.db import transaction

from ledger.services import Line, record
from pets.history import record_history
from pets.models import Pet
from pets.pricing import sale_quote


class SaleRefused(Exception):
    """Raised when a pet cannot be sold.

    The message is intended to be shown to the user.
    """

    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.status_code = status_code


def sell_pet(pet, actor):
    """Sell a pet, creating a ledger entry and marking the pet sold.

    Args:
        pet: The Pet instance to sell.
        actor: The User performing the sale (the owner).

    Returns:
        The created LedgerEntry.

    Raises:
        SaleRefused: When the pet cannot be sold (already sold, dead/archived owner,
            pays 0, or other validation failure). The exception carries a user-facing
            message and an HTTP status code (400, 403, or 409).
    """
    with transaction.atomic():
        # Lock the pet row and re-read with fresh club for current percent
        pet = Pet.objects.select_for_update().select_related("character__club").get(pk=pet.pk)

        # Re-check status
        if pet.status != Pet.Status.OWNED:
            raise SaleRefused("This pet has already been sold or removed.", status_code=409)

        # Re-check life state
        if pet.character.is_dead or pet.character.is_archived:
            raise SaleRefused("Dead or archived characters cannot sell pets.", status_code=403)

        # Get fresh quote from the club (pet_sale_percent may have changed)
        club = pet.character.club
        quote = sale_quote(pet, club)
        if not quote.can_sell:
            raise SaleRefused(quote.reason, status_code=400)

        # Create ledger entry of kind 'sale' with one coin line
        note = (
            f"Sold pet: {pet.name} ({pet.kind}), {quote.percent}% of {format_coins(quote.value_cp)}"
        )
        entry = record(
            character=pet.character,
            kind="sale",
            lines=[Line(coins=quote.coins_cp)],
            note=note,
            actor=actor,
        )

        # Capture pre-sale values for history
        old_values = {
            "status": pet.status,
            "is_active": pet.is_active,
            "shown_to_others": pet.shown_to_others,
            "name": pet.name,
            "kind": pet.kind,
            "value_cp": pet.value_cp,
        }

        # Store sale details and mark pet sold, clear active and shown_to_others
        pet.status = Pet.Status.SOLD
        pet.sale_coins_cp = quote.coins_cp
        pet.sale_percent = quote.percent
        pet.sale_entry = entry
        pet.is_active = False
        pet.shown_to_others = False
        pet.save()

        # Record history
        record_history(
            pet,
            "sold",
            actor,
            old=old_values,
            new={
                "coins_cp": quote.coins_cp,
                "percent": quote.percent,
                "entry_id": entry.pk,
            },
        )

        return entry


def format_coins(cp):
    """Format copper as a human-readable string (e.g., '10 gp')."""
    if cp is None:
        return ""
    from ledger.coins import coin_items

    text = " ".join(f"{n:,} {unit}" for n, unit in coin_items(cp))
    return f"-{text}" if cp < 0 else text
