## Round PR2480: Character edit odd values (2027-01-01)

**U248001 "Other" with no text asks for the text.** As a player, I want an error when I pick "Other" and type nothing, so that my species, class, background or pronouns are not erased. *(player_characters)*

- The error shows on the text box and nothing is saved.
- The blank option still clears the field.

**U248002 Inches with no feet asks for the feet.** As a player, I want to be asked for the feet when I give only inches, so that my height is right. *(player_characters)*

- 0 feet is accepted.

**U248003 Level is limited to 20.** As a player, I want a clear message when I enter a level above 20, so that my level matches the XP table. *(player_characters)*

- A character already above 20 still opens and keeps its level.

**U248004 One box after a save.** As a player, I want one message after a save that names the points I earned, so that the page stays short on a phone. *(player_characters)*

- The points and history entries do not change.
