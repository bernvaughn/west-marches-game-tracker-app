## Round 250: Players can hide a dashboard hint (2026-12-25)

A shared dismissal that later dashboard stories build on.

**U1250 A member hides a hint and it stays hidden for them.** As a member, I want to hide a hint, so that I do not see it again. *(accounts)*
- The dismissal is stored per member and key.
- A second dismissal refreshes the date.

**U1251 A hint can be hidden for one character only.** As a player, I want to hide a hint for one character, so that my other characters still show it. *(accounts)*
- Other characters and the member-level row stay as they are.

**U1252 A member cannot hide a hint for another member's character.** As a club, I want dismissals to stay personal, so that nobody changes another member's page. *(accounts)*
- Another member's character, or one from another club, gives 404.
- A site admin with no membership gets 403, and a bad key gets 400.

**U1253 The Dismiss control works with and without JavaScript.** As a member, I want the Dismiss button to work in any browser, so that I can always hide a hint. *(accounts)*
- With htmx the reply is an empty 200 and the hint disappears.
- A plain post returns to a safe `next`, else to the dashboard.

**U1254 A later story reads many dismissals in one query.** As a developer, I want one query for many hints, so that a dashboard stays fast. *(accounts)*
- `dismissed_at` and `dismissed_keys` return dates, and the caller decides expiry.
- `clear` shows the hint again.
