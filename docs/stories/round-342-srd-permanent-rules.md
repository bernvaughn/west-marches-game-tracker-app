## Round 342: SRD rows with a permanent rule get the effect (2026-12-26)

Built-in SRD rows whose text states a permanent rule now carry the matching effect.

**U1661 Species and lineages give their damage resistance.** As a player, I want my Tiefling or Dwarf to show its resistance, so that I do not add it by hand. *(characters)*
- A 2014 Tiefling shows fire resistance, and a Dwarf of either edition shows poison resistance.

**U1662 Speed features change the sheet speed.** As a player, I want Fast Movement and Unarmored Movement to change my speed, so that the number is right. *(characters)*
- A Barbarian loses the bonus in heavy armor, and a Monk loses it with armor or a shield.

**U1663 Skilled lets me pick three skills.** As a player, I want to pick three skills with Skilled, so that the sheet marks them proficient. *(characters)*
- Tools stay as text.

**U1664 A test flags a permanent rule with no effect.** As a developer, I want a test that fails on SRD text with a permanent resistance or speed rule and no effect, so that new rows do not repeat the gap. *(characters)*
- A short list of exempt rows holds temporary rules.
