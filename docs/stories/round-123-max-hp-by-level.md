## Round 123: Max HP worked out by level (2026-12-18)

**U739 Each class has a hit die.** As a club admin, I want each class to have a hit die, so that hit points can follow the class. *(character_options)*
- A hit die is d6, d8, d10 or d12. It can be blank.

**U740 SRD classes come with their hit die.** As a club admin, I want the SRD classes to have their hit die, so that I do not enter it. *(character_options)*
- Each SRD class has its die from the SRD.

**U741 A club admin chooses roll, fixed value or both for hit points.** As a club admin, I want to choose how my club takes hit points, so that the club plays its own way. *(accounts, character_build)*
- The choices are fixed value, roll or both. The default is both.

**U742 My max HP is worked out from my levels and my Constitution.** As a player, I want max HP to be the hit points of each level plus my Constitution modifier for each level, so that the sheet shows the working. *(character_build)*
- The first level of the first class gives the full die.
- Effects add to the total. The adjustment line stays last.

**U743 Existing characters keep their max HP, and later levels add on top.** As a player, I want my current max HP to stay as it is, so that the switch changes nothing for me. *(character_build)*
- Levels after the hand-entered number add on top of it.

**U744 A level correction removes the hit points of removed levels and keeps the history.** As a game master, I want a level correction to remove the hit points of the removed levels, so that the numbers stay true. *(character_build, player_characters)*
- A history row keeps each removed value. The level history is untouched.

**U745 I choose hit points for each new level, several at once.** As a player, I want to choose fixed or rolled hit points for many levels on one page, so that levelling up is quick. *(character_build)*
- The app rolls on Confirm and the history shows the roll.

**U746 I can undo a fixed hit point choice for 24 hours; a GM or club admin can clear any.** As a player, I want to undo a mistake, so that I can fix it. *(character_build)*
- The owner cannot undo a roll. A game master or club admin can clear any row.

**A103 Agents read hit dice and per-level hit points, and propose a class's hit die.** As an agent user, I want my agent to read hit dice and per-level hit points, so that it can advise me. *(agent_access)*
- An agent can propose a hit die for a class.
