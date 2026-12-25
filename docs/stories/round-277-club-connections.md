## Round 277: Club admins see and revoke every agent connection (2026-12-24)

A club admin who is not a game master could not open the agent connections page.

**U1384 A club admin sees and revokes every agent connection in the club.** As a club admin, I want to see every live agent token in the club and revoke any of them, so that I know who can act for the club. *(agent_access)*
- The page lists every live token with owner, label, created, expires and last used.
- Revoking another member's token sends the owner a notice.
- A non-GM admin sees no create form and no Batches card. A GM sees only their own tokens.
