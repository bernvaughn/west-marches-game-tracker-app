## Round 148: Feature grants (2026-12-20)

**U817 A feature or option grants damage resistance.** As a club admin, I want to set a damage resistance on a feature or a feature option, so the sheet can show it. *(character_options)*
- An effect with target "Damage resistance" names one damage type, or a player choice of damage types.
- The admin effect rows offer the damage types as keys.
- A resistance effect takes the amount "Resistance", has no value and always applies.

**U818 The sheet lists my damage resistances.** As a player, I want to see my damage resistances and where each comes from. *(character_build)*
- The skills and saves panel lists each resistance once, with every source.
- A source from an option reads "Feature: Option", such as "Fiendish Legacy: Infernal".
- Changing the option pick changes the list. The list is readable at 390 px and 1280 px.

**U819 A species feature or option grants spells.** As a club admin, I want a species feature, or an option of a species or subclass feature, to grant a cantrip or spell from a level. *(spells)*
- The "Granted spells" section shows on the species feature page, with an option select.
- A species grant starts from a character level and is always prepared.

**U820 The sheet shows spells from my species and options.** As a player, I want my species and option spells on the sheet, marked with their source. *(spells)*
- A grant joins the casting source of its species, or a block named after the species.
- A source that only grants spells offers no "Choose spells" picks.

**A114 An agent proposes resistance and species spell grants.** As a club agent, I want to propose resistance effects and spell grants on species features and options. *(agent_access)*
- `propose_option_feature` accepts spell grants on a species feature and on an option by name.
- `describe_mcp` explains the resistance effect and the new grant fields.
