"""Pricing for pet sales."""

from dataclasses import dataclass


@dataclass(frozen=True)
class SaleQuote:
    """The result of pricing a pet sale.

    Attributes:
        value_cp: The pet's value in copper.
        percent: The club's sale percentage (0 to 100).
        coins_cp: The amount the sale would pay, rounded down.
        reason: Empty when the sale pays; otherwise a short explanation of
            why it pays nothing.
    """

    value_cp: int
    percent: int
    coins_cp: int
    reason: str

    @property
    def can_sell(self) -> bool:
        """True when the sale would pay more than nothing."""
        return self.coins_cp > 0


def sale_quote(pet, club):
    """Return a :class:`SaleQuote` for selling ``pet`` at ``club``'s rate.

    Pure function: reads ``club.pet_sale_percent`` (not ``pet.character.club``)
    so a caller may pass a fresh club row, and makes no DB writes.
    Integer math rounds down.
    """
    percent = club.pet_sale_percent
    coins_cp = pet.value_cp * percent // 100

    if coins_cp == 0:
        if percent == 0:
            reason = "This club's pet sale rate is 0%, so a sale would pay nothing."
        else:
            reason = (
                f"At {percent}% this pet is worth less than 1 cp, "
                "so a sale would pay nothing."
            )
    else:
        reason = ""

    return SaleQuote(
        value_cp=pet.value_cp,
        percent=percent,
        coins_cp=coins_cp,
        reason=reason,
    )
