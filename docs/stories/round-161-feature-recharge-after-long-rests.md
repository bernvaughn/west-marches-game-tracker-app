## Round 161: A feature use comes back after a number of long rests (2026-12-20)

**A117 An admin or agent sets a feature use to come back after a number of long rests.** As a club admin or agent, I want a feature's recharge to be "after a number of long rests" with dice such as 1d4, so that a feature like Khoravar Lethargy Resilience is data. *(character_options, agent_access)*

- The recharge list has "After a number of long rests", and a "Recharge dice" field appears next to it.
- The dice follow the app's dice rules. Blank or bad dice are refused, and so are dice with another recharge.
- The sheet and the feature list show "1 use, after 1d4 long rests".

**U845 A play copy rolls how many long rests a spent use waits and counts them down.** As a player at the table, I want the play copy to roll the wait for a spent use and count it down, so that I know when the box is back. *(play_tracker)*

- Spending the last use rolls the dice or takes the player's roll.
- The box shows "Back after 3 more long rests".
- Each long rest lowers the number, and at 0 the box is back.
- Undo restores the box and the wait.
