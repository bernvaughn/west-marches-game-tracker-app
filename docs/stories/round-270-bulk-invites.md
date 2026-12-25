## Round 270: Bulk invites (2026-12-25)

A club admin who starts a club has to add each person one by one. A pasted list does it in one submit.

**U1350 A club admin invites a pasted list of people in one submit.** As a club admin, I want to paste several lines, pick one role and send, so that I add my whole group at once. *(accounts)*
- Each line is `email`, `Name <email>` or `email, name`. At most 50 people.
- One role applies to the whole batch: Player, Game master or Club admin.
- "Email each person a sign-in link" is on by default when site email is on.

**U1351 A bad line, a repeat or a full plan stops the whole batch and names the lines.** As a club admin, I want one mistake to stop the batch and tell me which lines, so that I never get half a group added. *(accounts)*
- The page names each bad line and keeps the pasted text.
- Nothing is created.

**U1352 One result list says what happened to each person.** As a club admin, I want a list of who was invited, offered or already in, so that I know what each person got. *(accounts)*
- The list shows Invited, Offered to an existing account or Already a member.
- A temporary password shows once, only when no sign-in link went out.
