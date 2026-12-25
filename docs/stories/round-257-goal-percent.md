## Round 257: The club goal percent counts value (2026-12-24)

A goal with 2 of 5 gp given showed "80% built", and the coin need read "2 gp gold pieces".

**U1285 The goal percent counts the value of what is given.** As a player, I want the percent to follow the value of each need, so that two met item needs do not hide a missing coin need. *(goals)*
- A coin counts as given, an item as its cost times quantity (1 gp each with no cost), a point as 10 gp.
- A goal that is not full never shows 100%.

**U1286 Every screen shows the same percent.** As a player, I want the dashboard card, the goal page, the goals index and the town street to agree, so that I trust the number. *(goals)*
- All of them use one function.

**U1287 The coin need reads in plain text.** As a player, I want "2 gp of 5 gp", so that the line has no doubled unit. *(goals)*
- The coin need on the goal page has no "gold pieces" text.

**U1288 A helper's share counts value.** As a player, I want my share of the goal to use the same weights, so that it adds up with the percent. *(goals)*
- The share is built value over total value.
