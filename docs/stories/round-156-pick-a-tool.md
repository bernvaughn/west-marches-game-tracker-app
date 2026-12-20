## Round 156: Pick a tool from a feature (2026-12-20)

**U839 A club admin gives a feature a "pick a tool" choice.** As a club admin, I want a feature to let a player pick a tool, or a skill or a tool, so that species such as Warforged and Khoravar work as data. *(character_options, character_build, agent_access)*

- The choice kinds Tool and Skill or tool take an optional list of allowed keys. Empty means any.
- A picked tool shows on the sheet tools list with the feature name as its source.
- A tool the character already has is not offered again.
- An agent can propose both kinds through MCP, and `describe_mcp` explains them.
- The old Skill and Expertise picks work as before.
