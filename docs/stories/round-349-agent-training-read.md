## Round 349: Agents read character training (2026-12-27)

**A143 Agents can check armor and weapon training.** As a GM, I want my agent to check training before I award gear. *(agent_access)*
- `get_character` and `preview_character` list armor, shield and weapon training with the sources of each grant.
- `training_known` tells agents when the sheet has enough data to check training.
- `get_character` reports true, false or null for each armor, shield or weapon item's `trained` field.
