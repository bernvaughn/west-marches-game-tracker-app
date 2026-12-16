## Round 80: security hardening (2026-12-16)

**U520 Club admin mail actions stay inside the club.** As a club admin, I want mail actions to reach only my club's people, so I cannot undo another club's spam complaint or probe addresses. *(mail)*
- Only a site admin clears a complaint flag. A club admin clears a bounce flag.
- An admin sends 3 sign-in emails per person per hour, across both welcome actions.
- The change-email page shows one message for every address.

**U480 OAuth client updates follow the registration rules.** As a game master, I want a change to my agent's OAuth client to face the same checks as a new registration, so a client cannot become a way to guess passwords. *(agent_access, security)*
- A change that adds a grant other than authorization code and refresh token, or a secret-based sign-in method, is refused. Redirect addresses face the same checks.
- Only a current game master or club admin of a club that is not archived can register a client. One person gets 10 registrations or changes an hour.
- The consent page shows the redirect host, says to approve only if you started the connection, and names another person who registered the client.

**U481 The club owner keeps the club admin role.** As the club owner, I want only myself or a site admin to be able to remove my club admin role, so a co-admin cannot lock me out of the club. *(accounts)*
- A co-admin who clears the owner's club admin box gets an error, and the role stays.
- The roles form shows that box as disabled, with the reason, to people who cannot change it.
- Any club admin can still change the owner's game master role.
- The owner and site admins can change the owner's roles as before.

**U484 OAuth settings follow RFC 9700.** As a club admin, I want agent sign-in to follow the current OAuth security rules, so a stolen token does little harm. *(agent_access)*
- The password and implicit grants are off, and a token in the query string is refused.
- Stored access and refresh tokens are kept as hashes only.
- A refresh token unused for 30 days is refused, and a replayed refresh token revokes its family.
- The deploy check fails on any `oauth2_provider` warning.

**U485 Vendored front-end files are checked for advisories.** As a club admin, I want the weekly scan to check the vendored htmx, Alpine, Bootstrap, Bootswatch and Bootstrap Icons files, so a new advisory reaches the Security tab. *(scripts)*
- `static/vendor/manifest.toml` lists each library with its version and paths, and a test fails if a version does not match its file.
- A HIGH or CRITICAL npm advisory is written to the SARIF file and fails the run.

**U483 Club actions need a POST, the exact club, and plain text.** As a club admin or game master, I want merges, newsletter changes, pet refusals and exports to act only on my own club and to treat typed text as text, so one club cannot change another. *(player_items, newsletter, pets, play_sessions)*
- A merge runs only from a POST, and only in the club where it was previewed.
- A newsletter issue is found only in the exact club, even if another club differs only in case.
- A pet refusal is plain text, and the attendance CSV guards cells that start with a tab or return.

