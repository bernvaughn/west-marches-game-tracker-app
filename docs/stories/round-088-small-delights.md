## Round 88: small delights (2026-12-16)

**U521 GMs post rumours.** As a game master, I want to post a one-line rumour with an optional map location or quest, so that players learn about hooks between sessions. *(play_sessions)*
- Game masters and club admins post, edit, close and reopen rumours. Players cannot.
- The text is one line, required, up to 140 characters. A location on the club's maps and a club quest are optional.
- The board is at `/<club>/sessions/rumours/` and follows the Sessions feature. A "Rumours" link sits on the sessions calendar page.
- A closed rumour is hidden from players and keeps its interest. Nothing is hard deleted in the app.
- Another club's rumour returns 404.

**U522 Players mark rumours they want to chase.** As a player, I want to mark a rumour "I want to go there", so that the game master knows what I want to do next. *(play_sessions, map, quests)*
- Each open rumour has one toggle button per member: "I want to go there" and "You want to go there – undo".
- Rumours are newest first. Players see the count and the names of interested members (changed by U2453).
- A player sees a location name and map link only when one of their characters has found it and the Map feature is on. Otherwise the line reads "Somewhere you have not found yet", with no link and no id in the HTML.
- A quest name shows only when the quest is live for players and the Quests feature is on.

**U523 GMs see rumour interest when they plan a session.** As a game master, I want to see which rumours players want to chase while I plan a session, so that I can prepare what they want. *(play_sessions)*
- The new and edit session pages show the open rumours in a side card, with the count and names of interested members.
- The card sorts by count, highest first, then newest.
- Game masters and club admins also see the counts and names on the rumour board.

**U524 The session page shows the likely party.** As a player or game master, I want to see who is likely to come and what they play, so that we can plan the party. *(play_sessions, player_characters)*
- A section after the answers shows one card per "yes" member: name, then each active character with class, role and level, and the level range, for example "Levels 3–5". It shows only when a member said yes and attendance is not confirmed.
- If the member pressed "Bringing this character", the card shows only that character. A character with no level shows "Level ?". Deactivated members and dead or archived characters never show.
- A header gives the group's level range and role mix, for example "Levels 2–6 · 2 front line, 1 support, 1 caster". "Maybe" answers show only as a count, for example "2 maybe".
- The first class gives the role: Barbarian, Fighter, Paladin → Front line. Bard, Cleric, Druid → Support. Monk, Ranger, Rogue → Striker. Sorcerer, Warlock, Wizard → Caster. Anything else → Flexible.
- A note says: "A preview. The GM records who played when they take attendance."

**U525 Downtime results end with a flavour line.** As a player, I want a short line of flavour with my downtime result, so that a bad roll still tells a small story. *(downtime)*
- An outcome can carry a flavour line of up to 200 characters. The result shows it in italics under the earned line.
- When an outcome earns nothing and has no flavour, the result shows one of about 8 built-in, setting-neutral lines.
- The result id picks the built-in line, so the line stays the same on reload.

**U526 GMs write flavour lines for downtime outcomes.** As a game master, I want to write a flavour line for each downtime outcome, so that results fit my world. *(downtime)*
- Game masters and club admins write flavour wherever they edit an outcome: the plain outcome table and the adventure builder.
- The flavour is optional, up to 200 characters.
- Another club's outcome returns 404.

**A91 Agents propose flavour lines for downtime outcomes.** As an agent, I want to propose flavour lines on downtime outcomes, so that a game master approves them with the rest of the action. *(agent_access, downtime)*
- `propose_downtime_action`, `propose_downtime_action_update`, `propose_bundle` and adventure trees accept an optional `flavour` key, up to 200 characters, on each entry.
- `get_downtime_action` returns the flavour.
- The preview and the diff show it.

**U527 The wheel shows a close roll.** As a player, I want the wheel to show when I nearly got something better, so that a bad roll feels close. *(downtime)*
- The result stores where the roll landed. Older results have no roll and never show a close roll.
- A roll is close when it lands within 15% of the slice's width from an edge, and the neighbour on that side is worth more.
- When close, the wheel stops near that edge and highlights only the better neighbour. A line says "So close! It nearly stopped on <label>.", or "something better" for a secret slice. The line also shows with reduced motion.
- When the roll is not close, no neighbour is highlighted.
- The odds of each outcome do not change.

**U528 Shopkeepers greet you.** As a player, I want the shopkeeper to greet me when I visit, so that the shop feels alive. *(shops)*
- The banner shows a speech bubble next to the keeper. The order is: after a sale, then low stock (a limited item with 1 to 3 left), then a return visit, then a first visit.
- The app records the first and last full page visit of each character to each club shop. Player stalls get no greeting.
- The line stays the same for a day. It updates after a sale made through htmx.
- With no acting character, the banner shows a first-visit line and records nothing.

**U529 Club admins write shopkeeper lines.** As a club admin, I want to write what a shopkeeper says, so that each shop has its own voice. *(shops)*
- Each shop has four lists of lines: after a sale, low stock, return visit and first visit. Each takes up to 10 lines of up to 120 characters, one per row.
- Club admins and site admins edit them from the Shopkeeper lines section of the Edit shop page. The shop page has no edit link. GMs and players get a 403.
- The page shows the limits, when each list shows, and the built-in lines. An empty list uses the built-in lines.
- Write {keeper} in a custom line to show the shopkeeper's name.
- Another club's shop returns 404.
