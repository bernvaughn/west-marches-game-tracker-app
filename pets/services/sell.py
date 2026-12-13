"""Service layer for selling pets (U281)."""

from django.db import transaction

from ledger.services import Line, record

from ..models import Pet, PetHistory
from ..permissions import SaleRefused


def sell_pet(pet: Pet, actor) -> Pet:
    """
    Sell a pet, record ledger entry, and update pet state.

    Args:
        pet: The Pet instance to sell (must be owned).
        actor: The user attempting the sale.

    Returns:
        The updated Pet instance.

    Raises:
        SaleRefused: If the sale cannot proceed.
    """
    with transaction.atomic():
        # Lock the pet row for update
        pet = Pet.objects.select_for_update().select_related("character__club").get(pk=pet.pk)

        # Check if the pet is already sold
        if pet.status != Pet.Status.OWNED:
            raise SaleRefused("Pet is not owned (already sold or removed).")

        # Check if the character is dead or archived
        if pet.character.is_dead or pet.character.is_archived:
            raise SaleRefused("Cannot sell a pet from a dead or archived character.")

        # Get the sale quote (coins and reason)
        from ..pricing import sale_quote

        quote = sale_quote(pet, pet.character.club)

        if not quote.can_sell:
            raise SaleRefused(quote.reason)

        # Calculate coins (rounded down)
        coins_cp = quote.coins_cp

        # Refuse if payment is zero
        if coins_cp == 0:
            raise SaleRefused("Sale would pay 0 coins.")

        # Record the ledger entry: one coin line, no item line
        ledger_entry = record(
            character=pet.character,
            kind="sale",
            lines=[Line(coins=coins_cp)],
            note=f"Sold pet: {pet.name} ({pet.kind}), {quote.percent}% of {coins_cp} cp",
            actor=actor,
        )

        # Update pet fields
        pet.status = Pet.Status.SOLD
        pet.sale_coins_cp = coins_cp
        pet.sale_percent = quote.percent
        pet.sale_entry = ledger_entry
        pet.is_active = False
        pet.shown_to_others = False
        pet.save(
            update_fields=[
                "status",
                "sale_coins_cp",
                "sale_percent",
                "sale_entry",
                "is_active",
                "shown_to_others",
            ]
        )

        # Record history
        old_values = {
            "status": pet.status,
            "is_active": pet.is_active,
            "shown_to_others": pet.shown_to_others,
        }
        new_values = {
            "status": Pet.Status.SOLD,
            "sale_coins_cp": coins_cp,
            "sale_percent": quote.percent,
            "is_active": False,
            "shown_to_others": False,
        }
        PetHistory.objects.create(
            pet=pet,
            kind=PetHistory.Kind.SOLD,
            actor=actor,
            old_value=old_values,
            new_value=new_values,
        )

        return pet
