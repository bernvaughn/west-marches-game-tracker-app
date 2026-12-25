## Round 254: A downtime action can have a per-week limit (2026-12-24)

A GM can cap how often one character starts an action in a club week.

**U1270 A GM sets or clears a per-week limit on an action.** As a GM, I want a "Per-week limit" field on the action form, so that no one repeats a strong action every week. *(downtime)*
- The field help says "Leave empty for no limit."
- An empty field means no limit. A limit of 0 is refused.

**U1271 A character at the limit cannot start again this club week.** As a GM, I want the start to refuse at the limit, so that the cap holds. *(downtime)*
- A plain spend and an adventure start both refuse with a plain message.
- No points are spent when a start is refused.

**U1272 The card shows how many starts are left.** As a player, I want to see "1 left this week" on a limited action, so that I can plan. *(downtime)*
- An action with no limit shows nothing.

**U1273 The card says "Done this week" at the limit.** As a player, I want a clear state when I cannot start again, so that I do not press a dead button. *(downtime)*
- The card has no Start button, and the result pop-up has no "Spin again".
- An adventure with an unfinished run keeps a "Continue adventure" link.

**U1274 The club week starts on Monday in the club time zone.** As a player, I want the week to follow my club clock, so that the reset is predictable. *(downtime)*
- A start late on Sunday club time does not count in the Monday week.
- Only my own character's starts of that action count.
