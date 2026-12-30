# Agent sign-in and club privacy

**U2389 Agent sign-in respects club access.** As a GM, I want my agent to see only the clubs and shops I can use. *(agent_access)*
- The consent page leaves out archived clubs and clubs where my GM membership ended.
- A client can make ten token revocation requests per minute before the server returns 429.
- A signed-out MCP request gets the same challenge for existing and unknown club slugs.
- A rotation proposal reports all shop IDs outside my club as unknown.
