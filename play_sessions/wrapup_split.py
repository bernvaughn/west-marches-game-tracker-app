"""Split a shared parcel between the characters who played. No database writes."""

from dataclasses import dataclass

from ledger.coins import format_coins
from ledger.services import Line

COINS = "coins"


@dataclass(frozen=True)
class Piece:
    """One thing a parcel holds: its coins (in copper) or one item line."""

    key: str
    name: str
    total: int
    item: object = None

    @property
    def is_coins(self):
        return self.key == COINS

    def text(self, amount):
        return format_coins(amount) if self.is_coins else f"{amount} {self.name}"


def parcel_pieces(parcel):
    """Item lines first, then the coins. Retired items are left out, as in a parcel fill."""
    out = [
        Piece(f"l{line.pk}", line.item.name, line.quantity, line.item)
        for line in parcel.lines.all()
        if not line.item.retired
    ]
    if parcel.coins:
        out.append(Piece(COINS, "coins", parcel.coins))
    return out


def even_split(pieces, char_pks):
    """The first split: {char pk: {piece key: amount}}.

    Coins and stacks divide evenly. The remainder and single items stay unassigned.
    """
    count = len(char_pks)
    shares = {}
    for pk in char_pks:
        shares[pk] = {
            piece.key: piece.total // count if count and piece.total > 1 else 0 for piece in pieces
        }
    return shares


def join_and(parts):
    if len(parts) <= 2:
        return " and ".join(parts)
    return ", ".join(parts[:-1]) + ", and " + parts[-1]


def left_over(pieces, assigned):
    """{piece key: amount not yet given} for the pieces with something left."""
    out = {}
    for piece in pieces:
        left = piece.total - assigned.get(piece.key, 0)
        if left > 0:
            out[piece.key] = left
    return out


def left_text(pieces, left):
    """'1 Silver dagger, 2 Torch, 3 cp' for what is left, or '' when nothing is."""
    return ", ".join(piece.text(left[piece.key]) for piece in pieces if piece.key in left)


def not_assigned_sentence(parts):
    """'2 Torch and 3 cp are not assigned. Save without them?'."""
    single = len(parts) == 1 and parts[0].split(" ", 1)[0] == "1"
    verb = "is" if single else "are"
    return f"{join_and(parts)} {verb} not assigned. Save without {'it' if single else 'them'}?"


def merge_lines(lines):
    """One coin line and one line per item, in the order first seen."""
    coins = 0
    items = {}
    order = []
    for line in lines:
        if line.item is None:
            coins += line.coins or 0
            if "coins" not in order:
                order.append("coins")
        else:
            if line.item.pk not in items:
                items[line.item.pk] = [line.item, 0]
                order.append(line.item.pk)
            items[line.item.pk][1] += line.quantity or 0
    out = []
    for key in order:
        if key == "coins":
            if coins:
                out.append(Line(coins=coins))
        else:
            item, quantity = items[key]
            if quantity:
                out.append(Line(item=item, quantity=quantity))
    return out
