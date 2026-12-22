## Round 181: SRD audit, edited marks and starting kits (2026-12-22)

Club admins, players and agents can see which SRD records a club changed, and which spells and kit items come from the SRD. A starting kit option can give several items.

**U878 See that a club changed an SRD species, class or background.** As a club admin, when I change an SRD species, class or background, it shows "SRD, edited", so I know it is no longer plain SRD. The credit line says the club changed some entries. A reseed keeps my change. Agents see the edited mark. *(character_options)*
- A changed SRD species, class or background shows "SRD, edited" and keeps its SRD mark.
- The credit line says the club changed some entries.
- A reseed keeps the change and reports that it kept it.
- The agent tools for species, classes and backgrounds return the edited mark.

**U879 See that a club changed an SRD item.** As a club admin, when I change an SRD item in the form, the grid, a CSV import or an agent change, it shows "SRD, edited" in the item list, on the item page and in pickers. A reseed keeps my change. Agents see the edited mark. *(items)*
- A change in the item form, the item grid, a CSV import or an applied agent change marks the item as edited.
- The item list, the item page and item pickers show "SRD, edited".
- A reseed keeps the change and reports that it kept it.
- `search_items` and `get_item` return the edited mark.

**U880 See which spells and kit items come from the SRD.** As a player, I see an SRD mark on each SRD spell in Choose spells and in the Spells panel of my sheet. As a club admin, I see an SRD mark on SRD items in the starting kit lists. *(spells, starting_equipment)*
- Each SRD spell shows an SRD mark in Choose spells.
- Each SRD spell shows an SRD mark in the Spells panel of the character sheet.
- SRD items show an SRD mark after the name on the kit template page and the entry list.
- A club's own spells and items show no SRD mark.

**U881 A starting kit choice gives every item of the option.** As a player, when a kit option lists several items, such as "leather armor, longbow, and 20 arrows", I get all of them. A 2024 Fighter can take kit A or kit B. *(starting_equipment)*
- A kit choice option can hold several items, and the claim gives all of them.
- A 2024 Fighter can take kit A or kit B. Kit B gives its own gold.
- A 2014 option that lists several items, such as the Fighter's "leather armor, longbow, and 20 arrows", gives all of them.
