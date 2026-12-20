## Round 129: Feature number formulas (2026-12-20)

**U773 A game master or agent can give a feature formulas from level and an ability modifier.** As a game master, I want a feature to hold named formulas, so that numbers like Temp HP follow the class level. *(character_options)*
- A feature holds up to 4 formulas. Each has a name, a number per level, a divisor and an optional ability.
- A formula needs a number per level or an ability.
- A formula name cannot repeat or match a level table column.
- Editing a feature in the GM form keeps its formulas.

**A107 An agent can propose formulas on a feature or a subclass feature.** As an agent, I want to propose formulas on a feature, so that a GM can review the numbers before they apply. *(agent_access)*
- A proposal to create or update a feature can carry formulas.
- A proposed subclass can carry formulas on its features.

**U774 The character sheet and the play copy show each formula's number.** As a player, I want to see each formula's number for my character, so that I do not work it out by hand. *(player_characters)*
- The sheet and the play copy show each formula's value, for example Temp HP 21 at druid level 7.
- When an ability score is blank, the text shows the formula instead.
