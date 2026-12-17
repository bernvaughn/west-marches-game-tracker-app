## Round 86: agents read the MCP description by topic (2026-12-16)

**A85 Agents read a short MCP index.** As an agent, I want a short index of the MCP description, so I can read it in one go and find what I need. *(agent_access)*
- `describe_mcp` can return the index: topics with their tools, kinds, limits, allowed values, features, units and the app version, under 15,000 characters.
- Every tool is in exactly one topic. A topic of a turned-off feature is left out.
- The call without arguments still returns everything for now.

**A86 Agents read one MCP topic or tool.** As an agent, I want to read one topic or one tool of the MCP description, so I get only the part I need. *(agent_access)*
- `describe_mcp(topic=...)` returns the topic's tool summaries and rules, under 25,000 characters. Names like "starting equipment" work.
- `describe_mcp(tool=...)` returns the full entry of one tool.
- An unknown name, both arguments, or a turned-off feature gives an error that lists the valid names.

**A87 Agents get the MCP description once, as compact JSON.** As an agent, I want the description sent once as compact JSON, so it does not cost twice the tokens. *(agent_access)*
- The result carries the description once, not as text and as structured content.
- The JSON has no indentation.

