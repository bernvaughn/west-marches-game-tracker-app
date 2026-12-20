## Round 144: Guided character setup (2026-12-20)

**U799 A new character has a setup list that fits it.** As a player, I want my new character to list only the setup steps that apply to it, so that I see what is left. *(player_characters)*
- Every character created after release starts in setup: by the guided steps, the full form or a game master. Existing characters never enter setup. Step status reflects saved character data.
- The hub "Set up {name}" lists Name, Class and origin, Starting gear, Magic items, Ability scores, Features and feats, Hit points, Spells, About your character and Ready to play, in that order.
- A step shows only when it applies. A non-caster has no Spells step. A level 1 character has no Hit points step.
- Each step shows Done, To do, Optional or Locked as text. A locked step gives its reason. An ordered list marks the current step. The player can open any unlocked step.
- Each step page shows "Step N of M: Label", a meter with a text equivalent and an "All steps" link under the header. N of M counts the applicable steps from Name to About. The count stays stable as the player completes steps.

**U800 Finish setup: ready to play.** As a player, I want to finish or stop the setup guide, so that my character leaves setup when I choose. *(player_characters)*
- When every required step is done, the hub shows "Ready to play" as the primary button.
- The hub shows "Stop the guide" as a secondary button at any time.
- Both buttons close setup and open the sheet with a success message. Undone steps stay on the normal to-do list.
- The optional About step never blocks "Ready to play".
- On a step page, "Skip for now" opens the next step and leaves this one as To do. "Finish later" opens the sheet and keeps setup open. "Save and continue" opens the next undone step after the current one, or the hub.

**U801 Start a character with guided steps that carry on into setup.** As a new player, I want the guided start to lead straight into the rest of setup, so that I do not miss a step. *(player_characters)*
- Before the character exists, the pages read "Step 1: Name" and "Step 2: Class and origin", without a total, and "More steps follow, based on your class."
- Creating a character from the guided steps or the full form opens setup at the first undone step. If creation claims gear and shows the reveal, "Continue" resumes setup.
- Each page has one h1 from the page header, the house card and one primary button. Nothing overflows at 390 px.

This story replaces the "Step 1 of 2" wording of U722.

**U802 Choose starting gear as a setup step.** As a player, I want to choose my starting gear as a setup step, so that I carry on to the next step after it. *(starting_equipment, player_characters)*
- The step applies when the club has an active starting equipment template. It is done when the gear is claimed, marked done, or there is nothing to grant.
- In setup the page shows the progress strip and "Save and continue", "Skip for now" and "Finish later".
- When the template has nothing to choose, creation still claims the gear and shows the reveal. The reveal button reads "Continue" in setup and "Go to character sheet" outside it.
- The page has one h1, house cards and one primary button. Nothing overflows at 390 px.

**U803 Pick magic starting items as a setup step.** As a player, I want to pick my magic starting items as a setup step, so that I carry on to the next step after it. *(starting_equipment)*
- The step applies when the template gives a magic item entitlement at the character's level.
- The step is locked, with a reason, until the starting gear is claimed. It is done when the magic claim is done or marked done.
- In setup the page shows the progress strip and the setup buttons. "Save and continue" opens the next undone step, or the hub.
- The page has one h1, house cards and one primary button. Nothing overflows at 390 px.

**U804 Set ability scores as a setup step.** As a player, I want to set my ability scores as a setup step, so that I carry on to the next step after it. *(character_build)*
- The step always applies. It is done when all six scores are set.
- In setup the page shows the progress strip and the setup buttons. Outside setup it keeps its own labels and "Cancel".
- Score fields use the house field style. Two or more errors also show an error summary.
- Below 576 px every control is at least 44 px high. Nothing overflows at 390 px.

**U805 Make feature and feat choices as a setup step.** As a player, I want to make my feature and feat choices as a setup step, so that I carry on to the next step after it. *(character_build)*
- The step applies when the character has a choice slot. It is done when no slot is open. A deferred choice counts as done.
- In setup the page shows the progress strip and the setup buttons. "Save and continue" opens the next undone step, or the hub.
- The page has one h1, house cards and one primary button. Other buttons are outline buttons.
- Nothing overflows at 390 px.

**U806 Choose hit points as a setup step.** As a player, I want to choose hit points for my levels as a setup step, so that I carry on to the next step after it. *(character_build)*
- The step applies when a level after the first has a hit die. It is done when no level waits for hit points.
- In setup the page shows the progress strip and the setup buttons. "Save and continue" opens the next undone step, or the hub.
- The page has one h1, house cards and one primary button. Nothing overflows at 390 px.

**U807 Choose spells as a setup step.** As a player, I want to choose my spells as a setup step, so that I carry on to the next step after it. *(spells)*
- The step applies when the character has a spellcasting source. It is done when no spell pick is missing.
- In setup the page shows the progress strip and the setup buttons. Outside setup it keeps "Preview" and "Confirm".
- The page has one h1, house cards and one primary button. Nothing overflows at 390 px.

**U808 Describe my character as an optional setup step.** As a player, I want to describe my character as an optional last step, so that I can add a description or skip it. *(player_characters)*
- The step "About your character" always shows and is marked Optional. It is done when the character has a description.
- The step never blocks "Ready to play".
- A small page holds the description field in the house card, with the progress strip and the setup buttons.

**U809 Resume setup from the dashboard or the sheet.** As a player, I want to come back to setup from the dashboard or the sheet, so that I continue where I stopped. *(accounts, player_characters)*
- While setup is open, the owner's dashboard Ready card shows one row, "Finish setting up {name}", with "N steps left". It replaces the per-step setup rows, and the badge counts it as one.
- The owner sees a sheet banner, "Setting up: step N of M", with "Continue" and "All steps".
- The dashboard row and "Continue" open the first applicable, unlocked and undone step. If none remains, they open the hub. "All steps" opens the hub.
- Only the owner sees the row and the banner. Other character editors see the progress strip and setup buttons on step pages.
- After setup closes, the per-step dashboard rows return unchanged.
