## Round 75: agents add subclasses by edition (2026-12-16)

**A84 Agents set the edition of a subclass, feat, feature or option.** As a club admin's agent, I want to set the rules edition on the character-option propose tools, so a 2014 row and a 2024 row can both exist. *(agent_access, character_options)*
- `edition` is `2014`, `2024` or `both`. Other values are refused.
- `describe_mcp` lists the allowed `editions`.

**A85 Agent names clash only within an edition.** As a club admin's agent, I want a name to clash only with a row or a pending proposal of the same edition, so 2014 and 2024 Eldritch Knight can coexist. *(agent_access, character_options)*
- A "both" row clashes with every edition.
- The message names the edition of the row that holds the name.

**A86 A subclass proposal carries its features.** As a club admin's agent, I want one subclass proposal to hold all its features, so the admin approves a class in one round. *(agent_access, character_options)*
- A subclass holds at most 30 features. `describe_mcp` lists `max_subclass_features`.

**A87 A bundle holds subclasses, feats and features.** As a club admin's agent, I want one bundle to hold subclasses, feats and features, so a whole class is one review. *(agent_access)*

**A88 The review page groups many features by subclass and level.** As a club admin, I want a long feature list grouped by subclass and level, so I can review it fast. *(agent_access)*

**A89 An edition change warns about characters who picked the row.** As a club admin, I want a warning when an edition change hides a row that characters picked, so I know before I approve. *(agent_access, character_options)*
- The warning counts the characters whose edition the new edition does not cover.

