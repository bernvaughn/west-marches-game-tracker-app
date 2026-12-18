## Round 119: SRD marks on items and edits (2026-12-18)

Club admins, players and agents can tell SRD items from a club's own, and see when a club changed an SRD record.

**U718 See which items come from the SRD.** As a club admin or player, I want an SRD mark on catalogue items and imported spell scrolls that come from the SRD, in the item list, on the item page and in item pickers, so that I can tell them from my club's own. Agents see the same mark. *(items)*
- SRD mark in the item list, on the item page and in item pickers.
- Imported "Spell Scroll: <spell>" items show it.
- Non-SRD kit items (Uniform, Insignia of Rank) and enchanted items do not. `search_items` and `get_item` return the mark.

**U719 See that a club changed an SRD record.** As a club admin, I want an SRD subclass, feat or feature that I changed to show "SRD, edited", so that I know the text is no longer plain SRD. The credit line says the club changed some entries. A reseed keeps my change and says so. *(character_options)*
- Edited SRD subclass, feat or feature shows "SRD, edited" and keeps its SRD mark.
- The credit line says the club changed some entries.
- A reseed keeps the change and reports that it kept it. Agents see the edited mark.
