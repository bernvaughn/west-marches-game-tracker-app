"""The max HP base. Today it is the number entered by hand."""

from . import numbers


def base(ctx, key):
    return numbers.Base(value=ctx.character.max_hp, label=numbers.BY_HAND)
