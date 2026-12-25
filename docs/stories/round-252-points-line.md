## Round 252: The dashboard says what points can get (2026-12-25)

A player with no saving goal sees what their points can get, and the downtime page sorts by cost.

**U1260 The dashboard says what a player's points can get.** As a player, I want a quiet line about my points, so that I know where to spend them. *(downtime)*
- It reads "You have 12 points. See what they can get." and links to the downtime page sorted by cost.

**U1261 The points line shows only with enough points and no goal.** As a player, I want the line only when it helps, so that the dashboard stays calm. *(downtime)*
- It shows with no saving goal and a balance at or above the cost of the costliest action the character may start.

**U1262 A player dismisses the points line for 14 days.** As a player, I want to hide the line, so that it does not nag me. *(downtime)*
- Dismiss hides it for that character for 14 days. There is no notice and no email.

**U1263 The downtime page sorts by cost.** As a player, I want to sort actions by cost, so that I see the costliest first. *(downtime)*
- A Sort control (Name, Cost) sits beside the filters. Cost sorts high to low, then by name. The default order does not change.

**U1264 The sort keeps the filters.** As a player, I want filters and sort to work together, so that I do not start over. *(downtime)*
- Changing the sort keeps the filters, and changing a filter keeps the sort.
