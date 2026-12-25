## Round 288: Unit labels and adventure titles (2026-12-25)

Shop text said "10 spike Spikes, Iron" and two adventure page titles ran into the site name.

**U1440 A stacked item label does not repeat the unit that the item name holds.** As a player, I want "10 Spikes, Iron" and "20 Arrows", so that shop text reads well. *(items)*
- When a word of the item name starts with the unit name (any case), the label leaves the unit out.
- "40 ft Rope" is unchanged.

**U1441 A shop bundle label does not repeat that unit.** As a player, I want "bundle of 100" next to "Arrows", so that I do not read the unit twice. *(shops)*
- A bundle of Parchment still reads "bundle of 10 sheet".

**U1442 The adventure page titles have " - " before the site name, and a test guards every title that uses block.super.** As a player, I want a clear tab title, so that I can tell tabs apart. *(downtime)*
- The titles are "Start adventure - <site name>" and "Adventure - <site name>".
- A test fails on a title with text before block.super and no " - ".
