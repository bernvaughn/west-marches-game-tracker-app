## Round 227: Late joiners know their starting level (2026-12-24)

Set-up says the level a new character starts at. Club admins get a one-time prompt to review it.

**U1114 Guided set-up says my starting level.** As a player, I want step 1 to say what level my character starts at, so that I do not guess. *(player_characters)*
- Step 1 says "Your character starts at level N."

**U1115 Guided set-up says the club sets the level.** As a player, I want to know the club chose the level, so that I know why. *(player_characters)*
- When the club level is above 1, or required, step 1 says the club starts new characters at level N.
- A level 1 club with no requirement says level 1 plainly.

**U1116 Club admin sees a prompt when characters outgrew the level.** As a club admin, I want a home notice when most characters are above the starting level, so that I can review the setting. *(accounts)*
- The notice shows when more than half of the active characters are above the level.
- It names the typical level and links to the club setting.

**U1117 The prompt goes away for good.** As a club admin, I want to dismiss the notice or save the setting once, so that it does not return. *(accounts)*
- Keep, or saving the starting level, ends the notice for the club.

**U1118 Only club admins see the prompt.** As a player or GM, I do not see the admin notice. *(accounts)*
- A player or GM never sees it and cannot dismiss it.
