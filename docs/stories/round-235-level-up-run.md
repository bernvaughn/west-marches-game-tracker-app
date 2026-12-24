## Round 235: A level-up runs as one sequence of pages (2026-12-24)

After "Level up to N" a character had up to four pages to find again from the dashboard. They now run one after the other with a step count, and the run ends on the sheet.

**U1079 A level-up goes from page to page.** As a player, I want each Confirm to take me to the next open step, so that I do not return to the dashboard between steps. *(player_characters)*
- "Level up to N" opens the first open step.
- Each save of level choices, hit points or spells opens the next open step.

**U1080 Each step says "Step N of M".** As a player, I want to see how far the run is, so that I know how much is left. *(player_characters)*
- The swap step counts in M.
- The strip hides when every step is done.

**U1081 Swap a spell comes last and is optional.** As a player, I want the swap offer after my other steps, so that I can skip it. *(spells)*
- The step says "(optional)".

**U1082 The run ends on the sheet.** As a player, I want to land on my sheet with the level-up fanfare, so that I see my new level. *(player_characters)*
- Skip and Swap both end the run on the sheet.
- A later save outside a run stays on the page.

**U1083 The spells step says what it does.** As a player, I want a clear button and a count of spells I still owe, so that I know if I am done. *(spells)*
- The button says "Confirm" in a level-up and "Save and continue" in set-up.
- A save with too few spells says how many are owed.
