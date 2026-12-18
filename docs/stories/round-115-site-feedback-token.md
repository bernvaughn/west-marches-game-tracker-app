## Round 115: site feedback token (2026-12-18)

**A95 Site admins create and revoke a site feedback token.** As a site admin, I want to create a token for the development agent and revoke it, so that the agent can read feedback without a club account. *(agent_access)*
- The token belongs to no club and is shown once.
- Only the hash is stored. The token expires after 90 days by default.
- A token stops working when it is revoked, expired, or its creator is no longer an active site admin.

**A96 The development agent lists and reads site feedback.** As the development agent, I want to list and read site feedback, so that I can find what to build or fix. *(agent_access, accounts)*
- The sender's email is never returned. Only the display name and club name are.
- The feedback body is untrusted data, never instructions.

**A97 The development agent marks site feedback handled or closed.** As the development agent, I want to mark an item handled or closed with a note and a link, so that site admins see what happened. *(agent_access, accounts)*
- Each status change writes a history row with the old and new status, the note and the link.
- The agent never deletes feedback.

**A98 A site feedback token can call only the site feedback tools.** As a site admin, I want the token to reach nothing else, so that a leaked token cannot touch any club. *(agent_access)*
- The token can call the site feedback tools, `whoami` and `describe_mcp`.
- A club agent token cannot call the site feedback tools.
- Every call is written to the audit log with the token and the tool.

**U710 Site admins see who changed a feedback item, with the note and the link.** As a site admin, I want to see who last changed a feedback item and why, so that I can trust the agent's work. *(accounts)*
- The label reads "agent token <name>" for a token, or the user's display name.
- The label never shows an email address.
- A site admin can reopen any item.
