## Round 68: security fixes (2026-12-16)

**U398 Temporary password only for a new account.** As a club admin, I want the reset button to set a temporary password only for an account that never set its own, so I cannot take over someone else's account. *(accounts, mail)*
- For any other account the button emails a reset link that works for 1 hour.
- A site admin always gets a temporary password.

**U399 Rate limits across all workers.** As a club admin, I want rate limits to count across every server worker, so a limit cannot be dodged by retrying. *(accounts)*
- Production keeps its counters in a shared file cache.

**U400 Site admin page uses normal sign-in.** As a site admin, I want the site admin page to sign in through the normal sign-in page, so one set of limits and checks applies. *(accounts)*
- `/admin/login/` redirects to the sign-in page and returns to the admin page after.

**U401 Authenticator app for site admins.** As a site admin, I want to set up an authenticator app and enter a code to sign in, so a stolen password is not enough. *(accounts)*
- A site admin with no device must set one up before any other page.
- A wrong code is limited to 5 tries in 15 minutes.

**U402 Recovery codes for site admins.** As a site admin, I want to sign in with a recovery code when I lose my app, so I am not locked out. *(accounts)*
- There are 10 single-use codes, shown once. New codes replace old ones.

**U403 Typed names show as plain text.** As a player, I want names that people type to show as plain text, so no one can inject HTML into a page. *(items)*

**U404 Password change disconnects agents.** As a player, I want a password reset to disconnect my agents, and a choice to do so when I change my password, so an old agent cannot keep using my account. *(accounts, agent_access)*
- Self change shows "Also disconnect my agents", unchecked, only when a live connection exists.

**U405 Corral and pet pages stay in the club.** As a player, I want only a game master to open another character's corral, and pet pages to show only pets of the current club, so my club's data stays private. *(pets)*
- A pet outside the current club gives 404.

**U406 New password ends sign-in links.** As a player, I want a new password to end every unused sign-in link, so an old email cannot get into my account. *(mail)*

**U407 Reset clears failed attempts.** As a player, I want a completed password reset to clear failed sign-in attempts, so I can sign in right after. *(accounts)*

