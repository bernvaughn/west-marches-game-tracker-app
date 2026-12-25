## Round 277: The set-up hub lists what is still open (2026-12-24)

After "Skip for now" on Magic items the hub had no "Ready to play" button and no message.

**U1374 The hub offers "Ready to play" while skipped steps are open.** As a player, I want to finish set-up once my class and origin are done, so that skipping a step does not trap me on the hub. *(player_characters)*
- "Ready to play" shows when only skippable or optional steps are open.
- Pressing it closes the set-up guide.

**U1375 "Still open" lists each open step with its link and cost.** As a player, I want to see what I skipped and what it costs, so that I can choose to finish it. *(player_characters)*
- Each open step shows a link, or a lock reason when it is locked.
- Each shows a line on what happens if it stays open; optional steps say "Optional".

**U1376 The hub names the step that blocks.** As a player, I want to know which step stops "Ready to play", so that I know what to do next. *(player_characters)*
- While Class and origin is open, the hub names it and shows no ready button.
- A ready request is refused with the step name.

**U1377 The step list has no "Ready to play" row.** As a player, I want the step list to hold only steps, so that no row reloads the page. *(player_characters)*
- The list has no link back to the hub.

**U1378 Finishing with open steps keeps them on the dashboard.** As a player, I want the open steps to stay on my dashboard, so that I do not lose track of them. *(player_characters)*
- The message says open steps stay on the dashboard.
- The steps still count as left.
