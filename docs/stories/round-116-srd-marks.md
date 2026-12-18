## Round 116: SRD marks (2026-12-18)

Club admins, players and agents can tell SRD records from a club's own, and see when a club changed one.

**U715 See which species, classes and backgrounds come from the SRD.** As a club admin, I want an SRD mark on each species, class and background on the options list, and in the feat and subclass pickers on the choices page, so that I can tell them from my club's own. Agents see the same mark.
- SRD mark on each SRD species, class and background on the options list.
- SRD mark in the feat and subclass pickers on the choices page.
- Aasimar and the 12 backgrounds without an SRD kit show no mark. `list_character_options` returns the mark.

**U716 See which items come from the SRD.** As a club admin or player, I see an SRD mark on catalogue items and imported spell scrolls that come from the SRD, in the item list, on the item page and in item pickers. Agents see the same mark.
- SRD mark in the item list, on the item page and in item pickers.
- Imported "Spell Scroll: <spell>" items show it.
- Non‑SRD kit items (Uniform, Insignia of Rank) and enchanted items do not. `search_items` and `get_item` return the mark.

**U717 See that a club changed an SRD record.** As a club admin, when I change an SRD subclass, feat or feature, it shows "SRD, edited" and keeps its SRD mark. The credit line says the club changed some entries. A reseed keeps my change and reports that it kept it. Agents see the edited mark.
- Edited SRD subclass, feat or feature shows "SRD, edited" and keeps its SRD mark.
- The credit line says the club changed some entries.
- A reseed keeps the change and reports that it kept it. Agents see the edited mark.