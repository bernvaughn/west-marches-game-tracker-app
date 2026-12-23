## Round 197: role loss ends agent connections (2026-12-23)

A person who loses the game master role, or is deactivated, loses their agent connections to that club.

**U1016 Role loss ends agent connections.** As a club admin, I want a person's agent connections to end when I remove their game master role or deactivate them, so that a leaked token cannot work again later. *(accounts, agent_access)*
- Removing the game master role revokes each live connection of that person in this club and writes one revoke audit row each.
- Deactivating a membership does the same.
- The OAuth access tokens, refresh tokens and grants of those connections are deleted.
- Giving the role back restores nothing. The person connects again.
- Connections of the same person in another club stay live.
