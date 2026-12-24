## Round 225: Warlock invocations follow the level table (2026-12-24)

A warlock got no new Eldritch Invocation at level 2, and a wizard did not know the site has no spellbook.

**U1104 A warlock gets invocation picks by level.** As a player, I want a new invocation pick at each level that adds one, so that my warlock is complete. *(character_build)*
- A 2024 warlock has 1, 3, 5 and 10 picks at levels 1, 2, 5 and 18.
- A 2014 warlock has 0, 2 and 3 picks at levels 1, 2 and 5.

**U1105 An existing club's invocation row follows the table after catch-up.** As a club admin, I want the catch-up to move the old fixed count to the level table, so that my warlocks get the new picks. *(character_options)*
- The row changes only when it still holds the old seeded count.
- A second run changes nothing. A bad level table gives a conflict and no write.

**U1106 A club's edited invocation row stays as it is.** As a club admin, I want my own changes kept, so that catch-up does not undo them. *(character_options)*
- An edited row, a non-SRD row and a row with another count are left alone.
- A row with its own description keeps its text.

**U1107 A wizard's spells step says what the site tracks.** As a wizard player, I want to know the site does not hold my spellbook, so that I keep it in Notes. *(spells)*
- The Choose spells page shows the line for a wizard and for no other caster.
