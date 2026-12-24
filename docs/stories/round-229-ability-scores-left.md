## Round 229: Small set-up points (2026-12-24)

The ability page says how many scores are left, and the preview keeps its buttons in reach.

**U1124 Each score list says how many are left.** As a player, I want each list of rolled or array scores to say how many of each number are left, so that I do not use a number too often. *(character_build)*
- A roll of 15, 14, 14, 12, 10, 8 shows "14 (2 left)".
- A number that is used up is disabled in the other lists.

**U1125 The page refuses a number used too often.** As a player, I want a clear error when I use a number more often than I have it, so that I can fix it. *(character_build)*
- A third 14 from a roll with two 14s gives an error on each field that holds a 14.

**U1126 Save and continue stays in reach on the preview.** As a player on a phone, I want the Save button of the ability preview to stay in view, so that I do not scroll four screens. *(character_build)*
- The button bar sticks at the bottom of the screen.

**U1127 The sheet always says who plays.** As a player, I want "Played by" to show a name, so that it is never blank. *(player_characters)*
- An owner with no display name shows "Member".

**U1128 The ability count script works on a phone.** As a player on a phone, I want the lists to update when I pick a number, so that the counts stay right. *(character_build)*
- Picking a 14 changes the other lists to "14 (1 left)".
