## Round 90: club goals and the Town (2026-12-16)

### Club goals

**U531 A GM sets a club goal.** As a game master, I want to create a club goal with a name, description, coin target, point target, and a building, so the club can work together toward something. *(goals)*
- Game masters and club admins can create, edit, and close goals. Players cannot.
- A goal has a status: Open, Finished, or Closed. It starts Open.
- The coin and point targets are optional; at least one must be set. Zero means "no target".
- A goal picks a building type from the shop building presets (for example Guild Hall, Temple, Tower). The building appears on the Town street (U536) when the goal finishes.
- The goal gets a street position like shops do, so it has a place on the street.
- The goal page is at `/<club>/goals/<id>/`. The list is at `/<club>/goals/`.
- Another club's goal returns 404.

**A92 A club admin turns club goals off.** As a club admin, I want to disable the Goals feature for my club, so the goals pages and navigation disappear without deleting data. *(goals)*
- The club has a feature toggle for Goals (on by default). Only club admins can change it.
- When off, the goals list and pages return 404, the navigation hides the goals link, and the goals card on the dashboard is hidden.
- Existing goals, gifts, and rewards stay in the database. Turning the feature back on restores everything.
- This follows the per-club feature toggles pattern (U225–U236).

**U532 Players give to a club goal from their character.** As a player, I want to give coins and items from my selected character toward an open club goal, so I help the club reach it. *(goals, ledger, player_characters, items)*
- On the goal page, a "Give" card shows the selected character's coins and inventory.
- The player enters an amount of coins and picks items with quantities, then confirms.
- Coins and items move through the normal ledger rules: a ledger entry records the gift, the character's coins drop, and items leave the inventory.
- A goal can also accept downtime points. A "Give points" button lets the player spend the character's unspent downtime points toward the goal.
- Gifts are recorded as GoalGift and GoalGiftItem (append-only). Each gift has a note and a date (defaults to today).
- A player can give multiple times. Game masters and club admins can also give on behalf of any character.
- Giving to a Finished or Closed goal is not allowed.

**U533 A club goal finishes once.** As a game master, I want a goal to finish automatically when its coin and point targets are both met, so the club sees the result without manual steps. *(goals)*
- When the last gift pushes the goal's total coins and points to meet or exceed both targets (if set), the goal's status becomes Finished and `finished_at` is set to now.
- A goal with only a coin target finishes when coins are met. A goal with only a point target finishes when points are met.
- A Finished goal no longer accepts gifts. Its page shows a "Finished" badge and the totals.
- A game master or club admin can also mark a goal Finished manually from the edit page.
- A Finished goal can be reopened (status back to Open) by a game master or club admin if they need to adjust something. It does not auto-finish again until targets are exceeded again.

**U534 Everyone sees a goal's progress and who helped.** As a player, I want to see how far a goal is from its targets and which characters gave to it, so I know who to thank. *(goals, player_characters)*
- The goal page shows a progress bar for coins and points, with the current totals and targets.
- Below it, a list of gifts shows each character's name, what they gave (coins, points, items), and when.
- Players see all gifts. The list is newest first.
- The progress and gift list are on the goal page, which is visible to all club members.

**U535 The GM picks what a finished goal opens.** As a game master, I want to choose what a finished goal unlocks—a shop, a quest, a downtime action, or a map location—so the club gets something new. *(goals, shops, quests, downtime, map)*
- On a Finished goal's page, a game master or club admin sees an "Add reward" button.
- They pick the kind (Shop, Quest, Downtime action, Map location) and the specific target.
- The target must belong to the same club and must be currently closed/hidden/inactive. Adding the reward opens it (sets it active/open/visible).
- A goal can have multiple rewards of different kinds. Each reward shows on the goal page with the kind, the target's name, and who opened it and when.
- The target stays open even if the goal is later closed or reopened.

### Town

**U536 A map location shows to the whole club.** As a game master, I want a finished goal's reward to reveal a map location to the whole club, so the club can visit it. *(goals, map)*
- When a Map location reward is added, the location's `discovered_by` is cleared (or set to the club) so every member sees it on the map.
- The location appears on the map with its normal visibility rules.
- If the location was already discovered, the reward still works but has no extra effect.

**U537 The Town shows building work and finished goal buildings.** As a player, I want the Town street to show a goal's building under construction while the goal is open, and the finished building when the goal finishes, so the Town reflects what the club is building. *(goals, shops)*
- While a goal is Open, its building appears on the Town street at its street position with a "Under construction" badge and a progress bar (coins/points).
- When the goal Finishes, the building loses the badge and looks like a normal shop building.
- When the goal is Closed, the building is removed from the street (or shown as a ruin, to be decided).
- The Town street is the same page as the shops street (U47), now showing shops, player stalls, and goal buildings in one street order.

**U538 The Town sky follows the club's time of day and season.** As a player, I want the Town page to show a sky that matches the club's current time of day and season, so the Town feels alive. *(shops, play_sessions)*
- The club has a time of day (Morning, Afternoon, Evening, Night) and a season (Spring, Summer, Autumn, Winter), set by game masters on the sessions calendar page or a club settings page.
- The Town page's banner/sky area changes colour and a small icon (sun, moon, snowflake, leaf) to match.
- This is purely visual; it does not affect gameplay.

**U539 Bunting hangs in the Town on session day.** As a player, I want bunting to appear across the Town street on the day of a scheduled session, so the Town feels festive. *(shops, play_sessions)*
- When the club has a session scheduled for today (in the club's time zone), the Town page shows bunting across the top of the street.
- The bunting is a simple SVG/css decoration, no JavaScript required.
- It appears only on the session day, not before or after.