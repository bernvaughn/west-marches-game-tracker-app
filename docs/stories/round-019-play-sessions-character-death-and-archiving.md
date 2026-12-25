## Round 19: play sessions, character death and archiving (2026-11-21)

Two new epics. The first adds play sessions to the club. The second lets a character die or be archived without losing its history.

Rules for every story in this round:

- Everything belongs to one club (U12). Nothing here sends email.
- Attendance and death are recorded per character, like map visits. RSVPs are per player (round 25).
- Nothing is deleted. Dying and archiving never remove a character's items, coins, ledger lines, or map credit.

### Play sessions

A **play session** is one scheduled game night. The club keeps a calendar of them and a record of who came.

**P1 Schedule a session.** As a game master or club admin, I want to add a play session to the club calendar with a date, a start time, an optional end time, a title, and notes, so players know when we play. *(sessions)* *(Changed by P23, round 28: a session no longer has a game master.)*
- A session has an optional location (a table, a Discord channel, a link).
- I can change or cancel a session. A cancelled session stays on the calendar, marked cancelled, so nobody turns up.
- A session in the past can still be edited, to fix its record.
- A session that has attendance or a wrap-up cannot be cancelled. It can still be edited.
- Dates and times are entered and shown in the club's time zone (P11).
- After I schedule a session, the success message has an "Add another session" link to the new-session form.

**P2 Repeat sessions.** As a game master or club admin, I want to make a session repeat weekly or every two weeks, so I do not add every Friday by hand. *(sessions)* *(Removed by P12, round 25.)*
- Repeating makes a set of ordinary sessions. Changing or cancelling one does not change the others, and I can cancel the rest of a set in one step.

**P3 The session calendar.** As a player, game master, or club admin, I want a calendar page showing the club's sessions by month, with an upcoming list on phones, so I can see when we play next. *(sessions)* *(Changed by P23, round 28: the calendar no longer shows a game master.)* *(Changed by U171, round 31: the agenda now shows sessions.)*
- Each day shows its sessions: title, time, and how many characters said yes.
- The club home page shows the next session (P4).
- The page offers a link that adds the club's sessions to a phone or desktop calendar app, read-only, that works without signing in to this site. Anyone holding the link can read the schedule, so an admin can reset it.
  - The feed asks calendar apps to refresh about once a day (`REFRESH-INTERVAL` and `X-PUBLISHED-TTL`, one day). Apple and Outlook follow this hint. Google Calendar ignores it and refreshes on its own schedule.
- Admins and game masters get an "Add session" button at the top of the page. On a wide screen, the day number of today and each later day opens the new session form with that date filled in.
- This calendar is separate from the availability agenda (U70), which plans shops, quests, and downtime actions. The agenda now shows sessions (U171).

**P4 Say I'm coming.** As a player, I want to say yes, maybe, or no to a session with one of my characters, so my game master knows who to plan for. *(sessions, player_characters)* *(Replaced by P13, round 25: answers are per player.)*
- I answer for a character, because attendance is per character. If I do not pick one, the selected character is used (U25).
- I can change my answer until the session starts. After that only a game master or club admin can.
- Sessions have no seat cap. Every "yes" counts.
- I see my own answers on my dashboard and my sheet.

**P5 Who is coming.** As a game master, I want to see each session's answers, with the players who have not answered, so I know the table before we start. *(sessions)* *(Changed by P14, round 25: the list shows players.)* *(Changed by P25, round 31: replaced by a single Answers card with player groups and one Answer for someone form.)*
- The list shows each character's name, level and class, with the player's name.
- A GM or club admin can answer for someone, so a player who tells me at the table counts.

**P6 Take attendance.** As a game master, I want to record who actually played, character by character, so the club has a true record. *(sessions, player_characters)* *(Changed by P15, round 25: the game master picks characters at the table.)*
- The attendance page starts from the "yes" answers and I can tick or untick anyone, including characters who never answered.
- A character is either "played" or not. Only characters that played count in P7 and P8.
- Attendance can be corrected afterwards. Each correction is recorded with who changed it and when.
- A dead or archived character (U138-U147) is never offered for new attendance.
- An ended session keeps characters who already have an attendance row.

**P7 Attendance history.** As a player, I want my character's sheet to list the sessions it played, with dates, so I can see its adventures. *(sessions, player_characters)*
- The list shows date and title. It links to nothing private.
- A club admin or game master sees the same list for any character.

**P8 Attendance report.** As a club admin, I want a report of how many sessions each character and each player has played in a date range, so I can see who is active and who has drifted. *(sessions)*
- Players are counted across all their characters. A player who brought two characters to one session counts as one session of attendance for the player.
- The report exports as a CSV.

**P9 Downtime points for attending.** As a club admin, I want to choose whether finishing attendance awards downtime action points (D1), and how many, so showing up is rewarded without extra work. *(sessions, downtime, ledger)* *(Changed by P27, round 33: the attendance award note uses the house date, for example "Attended Ruins of Karth on 26 Nov 2026".)*
- A club setting: no award (the default), or a number of points per character that played.
- Confirming attendance for the first time awards the points, once, with a note naming the session. Correcting attendance later adds or removes only the difference.
- Awards use the same ledger as D1, so they show in the character's history.

**P10 Session notes.** As a game master, I want to write a short recap on a session after it happens, so the club has a record. *(sessions)*
- Players see the recap on the session page. A separate GM-only note never shows to players, like location notes on the map.

**P11 Club time zone.** As a club admin, I want to set my club's time zone, so session times mean the same thing to everyone, wherever they are. *(accounts, sessions)*
- A club has one time zone, chosen from the standard list. A new club starts with the site's default, and the site admin's "new club" form can set it.
- Sessions (P1) store an exact moment and show it in the club's time zone, including daylight saving changes. The calendar feed (P3) carries the same moment, so a phone shows it in the viewer's own time.
- Changing the time zone later keeps each session's moment, so sessions can shift on the clock. The form warns about this before saving.
- Other dates in the app (ledger, awards) are unchanged.

### Characters: death and archiving

A character can be **dead**, which is part of its story and keeps it visible. A character can be **archived**, which only tucks it out of the way. They are separate: a dead character is not archived unless someone also archives it, and an archived character is not dead.

**U138 Mark a character dead.** As a player, I want to mark my character as dead, with the date it died and an optional note on how, so the club and its shops know. *(player_characters)*
- The date defaults to today and can be set to an earlier session date (P1). It cannot be in the future.
- A game master or club admin can mark any character dead and set the same fields.
- The note is shown to anyone who can see the character.
- Marking dead writes one history entry with who did it and when, so it is never a silent change.

**U139 Take it back.** As a game master or club admin, I want to undo a death, so a mistaken click or a resurrection in the story puts the character back in play. *(player_characters)*
- Players can undo only a death they marked themselves, and only within one day, to fix a slip. Otherwise a game master or club admin does it.
- Undoing clears the date and note, and is recorded in history. It does not give anything back that happened while the character was dead.

**U140 A dead character cannot buy.** As a club admin, I want a dead character to be unable to buy, so the dead do not shop. *(shops, player_characters, ledger)*
- A dead character cannot buy at a club shop or at a player stall (U64), cannot spend downtime points (D2), and cannot turn in items to a quest (Q1).
- The buy button is replaced by a short reason, for example "Aria Windrunner died on 2026-11-14".
- The server refuses these actions even if someone sends the request by hand, and nothing changes.
- A game master or club admin can still give and take items and coins by manual adjustment (U14), for example to settle an estate.

**U141 A dead character can still sell.** *(Superseded by U1392: dead characters no longer sell.)* As a player, I want my dead character to keep selling its junk, so its things still earn coins for the club's economy. *(shops, player_characters)*
- A dead character can set items aside as junk (U45), sell junk to club shops, and keep its player stall open (U64), including receiving payment when others buy.
- A dead character's coins and items stay on its sheet and in reports.
- Coins that a dead character earns, from junk sales or from its stall, keep going to that character. They collect on its sheet and cannot be spent, because a dead character cannot buy (U140). A game master or club admin can still adjust them (U14).
- A dead character cannot make new claims, such as starting equipment or map credit requests (M12), and cannot be sent into a party for a new session (P6).

**U142 Show the death on the shop.** *(Superseded by U1392: a dead character's stall is closed and not found.)* As a player browsing the street, I want a dead character's stall to show clearly that its owner has died, so I understand why it is still there. *(shops, player_characters)*
- The stall's banner shows a marker such as a tombstone, "In memory of <name>", and the date it died. The shopkeeper silhouette gets a sombre look.
- The stall otherwise works as before for buyers (U64, U65).
- The marker shows wherever the stall appears: the street, the shop page, and any list of player shops.

**U143 Show the death on the sheet.** As a player, I want a dead character's sheet and list entries to show a clear "Died <date>" badge and the note, so nobody mistakes it for a living one. *(player_characters)*
- The badge shows on the character sheet, the character list, the top-bar character picker, and printouts (U35).
- Dead characters sort after living ones in pickers, but stay selectable (U25).
- A club admin can filter the character list to "living", "dead", or "all".

**U144 Archive a character.** As a player, I want to archive a character I am done with, so it stops cluttering my lists. *(player_characters)*
- An archived character disappears from the character list, the top-bar picker, the street, party pickers, the map, and attendance (P6). Its player stall closes and leaves the street.
- A game master or club admin can archive any character. A player can archive only their own.
- Archiving is allowed for living or dead characters. If the selected character is archived, the app chooses another of mine, or none.
- Archiving writes a history entry. Nothing else changes: items, coins, ledger lines, and map credit stay as they are.
- Archived characters never act. No buying, selling, spending, turning in, or awards, until they are unarchived. Manual adjustments by a game master or club admin are still possible, with a visible warning.

**U145 The archive screen.** As a player, I want one screen listing my archived characters, so I can find one and bring it back. *(player_characters)*
- It shows each character's name, class and level, the date it was archived, and whether it died (and when).
- Each row has an "Unarchive" button. Unarchiving returns the character to every list. A character that was dead stays dead.
- If the character was shopping, its stall comes back closed, not open, so a reopened stall is a deliberate choice.
- Game masters and club admins see every archived character in the club, with the owner's name and a filter by owner.
- The archive screen is linked from the "More" menu and the character list, so it is findable but out of the way.

**U146 Archive and death for agents and approvals.** As a game master, I want my agent and the approvals inbox to respect dead and archived characters, so a batch of awards is not applied to a character that cannot receive it. *(agent_access, ledger)*
- Agent character lookup marks each character as living, dead, or archived. Archived characters are left out of searches unless asked for.
- A proposed batch (A3) that names an archived character is held back with a clear warning on the review page until I fix or confirm the line (A4). A dead character can still receive awards through a game master's confirmation.
- Pending requests (D4, M12, U13) from a character that is later archived stay visible to approvers, marked archived, and can still be answered.

**U147 Death and archive in the history and reports.** As a club admin, I want deaths, archives, and unarchives to show in the club's history and in a "Fallen" list, so the club has a record. *(player_characters, ledger)*
- Every change (U138, U139, U144, U145) is one history entry with who, when, and the note.
- A "Fallen" page lists dead characters with the date, owner, and note, newest first, including archived ones. Players can see it too.
- The Fallen page can show each character's sessions played (P7), once sessions exist.

