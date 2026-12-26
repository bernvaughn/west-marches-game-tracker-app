## Round 342: Agents list effect gaps (2026-12-26)

**A140 Agents list a feature whose text states a rule with no effect.** As a club admin, I want my agent to list features whose text states a rule that no effect carries, so that it can propose the effect. *(agent_access)*
- `list_effect_gaps` lists a feature with the base AC text and no effect, with the suggested effect.

**A141 Agents list feat and feature option gaps for their own club.** As a club admin, I want the list to include feats and feature options, so that I can audit the whole club. *(agent_access)*
- Rows from another club never show.

**A142 A covered or dismissed hint is hidden, and the query count is flat.** As a club admin, I want covered and dismissed hints hidden unless I ask, so that the list stays short. *(agent_access)*
- `include_dismissed` shows dismissed hints.
- `describe_mcp` documents the tool, and the query count does not grow with the row count.
