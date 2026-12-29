# SRD restore costs and Elemental Affinity

**U2378 Restore a subclass feature by spending a resource.** As a player with a 2024 Berserker, Devotion Paladin, Draconic Sorcerer or Fiend Warlock, I want the sheet to offer the SRD restore cost for my capstone feature. *(character_options, play_tracker)*

- Intimidating Presence costs a Rage use, Holy Nimbus a level 5 spell slot, Dragon Wings 3 Sorcery Points and Hurl Through Hell a Pact Magic slot.
- An existing club gets the costs from `seed_srd_features --apply`. Edited rows stay.

**U237801 Elemental Affinity gives resistance.** As a Draconic Sorcerer, I want my chosen damage type to show as a resistance on the sheet. *(character_options, character_build)*

- Acid, Cold, Fire, Lightning and Poison each give Resistance to that type.

**U237802 Agents see the restore cost.** As an agent, I want `list_option_features` to return `restore_with`. *(agent_access)*
