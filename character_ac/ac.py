"""The AC base and the worn loader. Stubs: the AC slice fills them."""

from character_build import numbers


def base(ctx, key):
    """Return today's hand-entered AC as the base."""
    return numbers.Base(value=ctx.character.armor_class, label=numbers.BY_HAND)


def worn_loader(character, state):
    """Return the worn state, or None. None keeps every condition unmet."""
    return None
