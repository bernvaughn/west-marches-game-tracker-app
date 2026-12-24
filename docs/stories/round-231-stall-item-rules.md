## Round 231: Stalls refuse items that cannot be sold (2026-12-24)

A zero-value item listed at 0 cp and its purchase crashed. A full container could be sold unopened.

**U1133 A stall does not list items that cannot be sold.** As a player, I want a stall to hide items with no value and containers that hold coins or items, so that nobody buys what the price does not cover. *(shops)*
- A zero-value item is not listed in a stall, the Town or "Where to buy".
- A container with slots or a coin range is not listed there either.
- A buy request for such an item shows a plain message and records nothing.
- The item menu on my sheet says why the item cannot be sold.
