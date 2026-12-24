## Round 207: GM table roster (2026-12-23)

A GM runs a table from one roster: the numbers they need, a place to track the fight, and a printout.

**U1026 GM sees the table roster.** As a game master, I want one row per character with the numbers I need, so that I do not open each sheet during play. *(play_tracker)*
- Each row shows name, player, class and level, AC, passive Perception, max HP, initiative bonus and speed.
- Four blank rows follow for monsters and guests.
- Only game masters and club admins see the roster.

**U1027 GM tracks turn order and hit points on the roster.** As a game master, I want to track initiative, hit points, conditions and notes, so that I can run a fight from one page. *(play_tracker)*
- I enter an initiative roll and sort the rows by it. Current hit points change with plus and minus.
- The values are saved per session and table. They survive a reload and show on a second device.
- Saving never changes a character sheet or a play copy.
- Clear asks for a confirm, then blanks the tracked values.

**U1028 GM prints the table roster on one page.** As a game master, I want to print the roster, so that I have a paper copy at the table. *(play_tracker)*
- Up to 8 characters fit on one Letter or A4 page.
- The page is black on white, with text of 8pt or more and empty boxes to write in.

**U1061 Each table has its own roster.** As a game master running one of several tables, I want my roster to hold only my table, so that another GM cannot wipe my notes. *(play_tracker)*
- The roster shows the characters seated at my table. With no table, or a session with only the club table, it shows the whole session.
- Rows are saved per table. Clear removes only the rows of the table shown, and its confirmation names the table.
- I can open another table's roster to read it. Only its GM or a club admin can change it.
