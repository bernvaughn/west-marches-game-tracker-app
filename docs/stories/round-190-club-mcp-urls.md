## Round 190: one MCP URL per club (2026-12-23)

Claude and some IDEs treat the server URL as the identity of a connection. Each club gets its own URL.

**A123 One MCP URL per club.** As a game master, I want a separate MCP URL for each club, so that I can connect my agent to more than one club. *(agent_access)*
- `/mcp/<club-slug>` runs the club tools for a token of that club. A token of another club, a site feedback token or no token gets 401. An unknown slug gets 404.
- Sign-in with the resource set to that URL shows that club with no picker, and binds the connection to it.
- A person who is not a game master of that club cannot approve the sign-in.
- The sign-in discovery document and the 401 challenge name the club URL. Plain `/mcp` works as before.
- The Agent connections page shows the club URL.
