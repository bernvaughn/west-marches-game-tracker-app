## Round 27: after the session (2026-11-27)

A mock session (Gwen the game master, Alice and Bob as players) found gaps after a game night. This round closes them. No new models; counts and milestones are computed from `SessionAttendance`.

Rules for every story in this round:
- Attendance stays per character. That is the record of who played, and it is what history, the report, and downtime points use.
- The wrap-up panel shows only for game masters and club admins.
- All new numbers (sessions played, milestones) are computed from `SessionAttendance` rows.

**P19 Attendance: add any player, show who played.** *(play_sessions)* This changes P15, which only added players who "never answered".
- The "Add a member" menu lists every member who is not already "yes", labelled with their answer ("Bob (maybe)"). The label no longer says "never answered".
- Adding a "maybe" or "no" member sets their RSVP to yes, records who did it, and shows their characters to tick.
- A member who is already "yes" is never offered twice.
- After attendance is saved, the session page lists the characters who played by name ("Played: Aria Windrunner, Borin Stonefist"). It no longer says "recorded for N characters".
- Characters with `played=False` are not listed.

**P20 One upcoming list with RSVP buttons.** *(play_sessions, accounts)* This changes P13 (the dashboard card) and P18 (the dashboard list).
- The player dashboard shows one "Upcoming sessions" card. "My Sessions" is gone.
- The card heading shows once.
- Each non-cancelled row that has not started shows Yes / Maybe / No buttons and the current answer. A press saves it and returns to the same page. Buttons work without JavaScript.
- The sessions page list and the club home list keep the badge and link only.
- Session detail RSVP section still works.

**P21 Session wrap-up.** *(play_sessions, accounts, player_characters)* *(Changed by P24, round 31: downtime link prefilled with characters who played; loot row shows Done badge when an award ledger entry exists for the session.)* *(Changed by P26, round 33: the session desk shows the same rows with Done states.)* *(Changed by P27, round 33: Award Loot and Downtime points opened with ?session return to the session page.)*
- A "Wrap up" panel for game masters and club admins on the most recent non-cancelled ended session in the last 14 days.
- "Attendance confirmed" and "Recap written" show done or not done, with links.
- "Award loot" and "Downtime points" are links with no done state (no new model).
- The session desk "After the session" Award Loot link carries `?session=<id>` of the latest ended session, within 14 days. Otherwise it stays as now.
- Award Loot with `?session=<id>` ticks characters with `played=True`, fills the note with the session title, and sets the date to the session date. A bad or foreign id is ignored. Without it, the page is unchanged.

**P22 Last session card, tally and milestones.** *(play_sessions, accounts)* *(Changed by round 31: attendance streak added.)* *(Changed by P28, round 33: a session with no attendance rows is skipped by the streak and the tally, and the card says attendance has not been taken yet.)*
- Card shows the latest ended, non-cancelled session in the club.
- Recap shown, never `gm_notes`.
- "You played as <character>" or "You did not play".
- Tally = sessions the selected character played.
- Milestones: 1 "First steps", 5 "Regular", 10 "Veteran", 25 "Legend".
- "New" mark for 7 days after the session that reached it.
- Attendance streak: consecutive ended, non-cancelled sessions the character played. A cancelled session does not break the streak. Shows "N in a row" with a flame badge from 2 up. Shows "Your best streak." when current equals best. Computed from SessionAttendance.
- Hidden when no session has ended.
- No inline style. Does not print.

**Q6 Quest turn-in celebration.** *(quests)*
- After a turn-in, reward items animate with the existing loot fanfare. A coin-only reward still celebrates. A failed turn-in does not.
- Replay button, sound off by default, honours reduced motion. The toast stays.

