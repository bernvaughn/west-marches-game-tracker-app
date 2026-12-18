## Round 120: AC from worn items and features (2026-12-18)

**U720 Items hold armor data.** As a club admin, I want an item to hold a base AC, a Dexterity rule and an AC bonus, so that the sheet can work AC out from what a character wears. *(items)*
- Base AC is 1 to 30. The Dexterity rule is full, at most 2, or none. An AC bonus is −10 to +10, not 0.
- A Dexterity rule is set exactly when base AC is set. The database refuses anything else.

**U721 Worn armor makes conditional effects count.** As a player, I want a feature such as Defense to count when I wear armor, so that my numbers match what I wear. *(character_build, character_ac)*
- An effect with a condition counts when the worn state is known and the condition holds.
- A feature with an AC-without-armor effect never changes another number.

**U722 The sheet works out my AC from the best base and shows its sum.** As a player, I want my sheet to work out AC from the best base I can use, so that I do not add it up myself. *(character_ac)*

**U723 I see my AC with and without my shield.** As a player, I want to see AC with and without my shield, so that I know what changes when I put it down. *(character_ac)*

**U724 My hand-entered AC stays until I choose to work it out.** As a player, I want my typed AC to stay until I switch, so that nothing changes by surprise. *(character_ac)*

**U725 I mark an owned item to apply to AC as armor, shield or bonus.** As a player, I want to mark an item I own as worn for AC, so that the sheet counts it. *(character_ac, player_items)*

**U726 Club admins edit armor data in the item form, CSV and grid.** As a club admin, I want to edit base AC, Dexterity rule and AC bonus where I edit items, so that I can fill armor data fast. *(items)*

**U727 SRD armor, shields and AC features come with their numbers.** As a club admin, I want SRD armor, shields and AC features to carry their numbers, so that I do not type them in. *(items, character_options)*

**A101 Agents read and propose item armor data.** As an agent, I want to read and propose item armor data, so that a club admin can approve it. *(agent_access, items)*
