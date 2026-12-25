## Round 281: Agent connections page has plain steps and a help page (2026-12-25)

The connections page showed a token and a URL and nothing else. It now gives set-up steps, a Copy button for each value and a help page.

**U1405 The connections page lists set-up steps and a Copy button for the address.** As a game master, I want numbered steps in plain words, so that I can connect an assistant app without help. *(agent_access)*
- The steps say how to make a token and where to paste each value.
- The address is in a read-only field with a Copy button.

**U1406 A new token shows the token and the header value, each with a Copy button.** As a game master, I want to copy the token or the full Authorization value, so that I paste it without a typo. *(agent_access)*
- Both fields show once, right after "Create token".

**U1407 A help page explains connections, limits, revoking and failures.** As a game master or club admin, I want a help page, so that I know what an agent can do and what to do when it fails. *(agent_access)*
- The connections page links to it.
- A player cannot open it.

**U1408 The help page follows the plan gate.** As the club owner, I want agent pages to need the Plus plan, so that the help page is not open to a Free club. *(agent_access)*
