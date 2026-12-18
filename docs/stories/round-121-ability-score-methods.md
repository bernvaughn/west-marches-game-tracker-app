## Round 121: Ability scores by roll, array, point buy or free entry (2026-12-18)

**U725 My ability scores are worked out from a base by my club's method.** As a player, I want my six ability scores to be a base plus the effects of my species, background and feats, so that the sheet shows the working. *(character_build, player_characters, core)*
- A character has a method: roll, standard array, point buy or free entry. A blank method means the scores were entered by hand.
- A blank method keeps today's numbers. A set method counts every effect.
- The Numbers panel names the method on the base line.
- Dice formulas such as 3d6, 4d6kh3, 2d6+6 and 1d20 are accepted, and the app refuses the rest.

**U726 A club admin chooses the ability score methods, budget and roll formula.** As a club admin, I want to switch methods on or off, set the point buy budget and set the roll formula, so that the club plays its own way. *(accounts, character_build)*
- At least one method stays on.
- The budget is 0 to 54. The formula shows in words.

**U727 I roll, take the array, buy points or enter my scores, then assign them.** As a player, I want one page for the ability score methods, so that I can set my scores and see the preview before I confirm. *(character_build)*
- The roll is made on the server and kept.
- I see the preview before I confirm.

**U728 I can undo my ability scores for 24 hours, and every roll stays in the history.** As a player, I want to undo my assignment for 24 hours, so that I can fix a mistake. *(character_build)*
- Undo keeps the roll. A game master or club admin may undo at any time.
- The history lists every roll with its dice.

**U729 The character form respects my ability score method.** As a player, I want the character form to follow my method, so that I do not type over a computed base. *(player_characters)*
- A character with a method shows the base read-only, with a link to the page.

**A101 Agents read a character's ability method, rolls and club rules.** As an agent user, I want my agent to read the method, base and latest roll of a character, and the club's rules, so that it can advise me. *(agent_access)*
- `get_character` shows the method, base and latest roll. `whoami` shows the club rules.
