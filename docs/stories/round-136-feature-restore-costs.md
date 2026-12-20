## Round 136: Feature restore costs (2026-12-20)

**U791 A feature can show what spell slot restores a use.** As a club admin, I want to set a restore cost so players can read it on their character sheets. *(character_options)*
- A feature with uses can name a spell slot of a minimum level or a Pact Magic slot.
- The feature editor can set or clear the cost. The sheet shows it alongside the uses and recharge.

**A110 An agent can propose a feature's restore cost.** As an agent, I want to propose a restore cost on a new or existing feature for club admin review. *(agent_access)*
- An update can set or clear the cost. Omitting it keeps the current cost.
- The proposal preview and get_character show the cost in the uses text.
