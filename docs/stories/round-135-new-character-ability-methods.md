## Round 135: New-character ability methods (2026-12-20)

**U786 Choose an ability score method on the new-character form.** As a player, I want to choose roll, standard array, point buy or free entry before I give my scores, so that I make my character the club's way. *(player_characters)*
- I see only the methods my club has switched on, with its point-buy budget and roll formula.
- Free entry is listed last.
- I can choose Later and set my scores after I save.

**U787 See my scores, modifiers and what is left as I assign them.** As a player, I want to see the result of each choice as I assign scores. *(player_characters)*
- Each score shows its modifier.
- Point buy shows points left.
- The array and a roll show the numbers I have yet to assign.
- The preview updates in place and a polite live region announces the update.

**U788 My roll on the new-character form is kept.** As a player, I want to keep the numbers I rolled while I make my character. *(player_characters)*
- The server rolls the scores.
- Reloading the form or choosing Roll again shows the same six numbers.
- The new character keeps the roll in its score history.

**U789 With free entry off, the new-character form has no raw score boxes.** As a club member, I want new characters to follow my club's score rules. *(player_characters)*
- No one sees raw score boxes on the new-character form when the club has free entry off, game masters included.
- The server does not accept raw scores from a POST.

**U790 AC, max HP and carrying capacity are worked out for a new character.** As a player, I want the form to calculate these values for me. *(player_characters)*
- The new-character form does not ask for AC, max HP or carrying capacity.
- “Set by hand” offers overrides for an existing character.
