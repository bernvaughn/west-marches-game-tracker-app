## Round 33: smoother workflow between sessions (2026-12-04)

Goal: make the days around a game night easier. A game master sees one checklist for before and after a session. A player hears when something is awarded and sees what is left to do before the next session. The owner kept P26, P27, P28 and U173 and cut U174 (trophy cabinet).

**P26 GM desk: one checklist for before and after a session.** As a game master or club admin, I want my club home page to show one checklist for before and after a session, so I can finish wrap-up and prepare the next session without opening each page. *(play_sessions, accounts)*
- The desk shows the wrap-up rows for the P21 wrap-up session (latest ended, not cancelled, last 14 days): Attendance, Recap, Loot and Downtime points, with the same links as the session page.
- Attendance, Recap and Loot show Done or Not done. Downtime points never shows Done, because the app cannot check it. Its link is prefilled with the characters who played (P24).
- It shows "N of 3 done" with a meter that has text, not only colour. A "Session wrapped up" badge shows when all three rows are done.
- The session page and the desk use one shared function for the done states.
- A "Before the next session" block covers the next non-cancelled session: players who said yes, players who have not answered (with a link to the session page), and shops that leave the street before the session (S13 rule).
- With no ended session in the last 14 days, the wrap-up block is hidden. With no upcoming session, the "Before the next session" block is hidden.
- Only game masters and club admins see the desk. Players see no change. No new model. Works on a phone first.
- This changes P21 and U118.

**P27 Tell players about awards, and bring the GM back to wrap-up.** As a player, I want to be told when a game master awards my character something, and as a game master I want to return to the wrap-up after awarding, so nobody has to check the ledger. *(play_sessions, player_characters, downtime, items)*
- Awarding loot or coins from the Award Loot form creates one dismissible "Update" notice for the owner of each character that gains something.
- A gain of downtime points from the points form creates one notice per character for the owner.
- A gain from the manual adjust form creates a notice. A take, a consume or a correction does not.
- Default text: "Gwen the GM awarded Aria Windrunner 50 gp, 2 x Healing potion (The Sunless Cellar)." The note or the session title ends the sentence when given.
- No notice goes to the person who made the award. No notice goes for request approvals (U172 already notifies) or for attendance awards (P9).
- Award Loot opened with `?session=<id>` returns to that session page after saving, and the wrap-up panel shows Done. The Downtime points form opened with `?session=<id>` also returns to that session page. A bad or foreign id is ignored. Without `?session`, the redirects do not change.
- New attendance award notes read "Attended Ruins of Karth on 26 Nov 2026".
- Uses `PlayerNotice` of kind generic, as U172 does. No model change.
- This changes P21 and P9.

**P28 Last session card waits for attendance.** As a player, I want the Last session card to say that attendance has not been taken yet, instead of "You did not play", so I do not feel absent and my streak does not reset before the game master has finished. *(play_sessions, accounts)*
- A session with no attendance rows for any character counts as "attendance not taken". This matches the wrap-up panel.
- The card then says "Attendance has not been taken yet." in place of "You did not play."
- The attendance streak and the tally skip a session with no attendance rows. They do not reset the streak.
- Once any attendance row exists for the session, the old rules apply: a character with no played row did not play.
- Fixed in PR 794. This changes P22.

**U173 Ready for the next session.** As a player, I want a card under the dashboard header that lists what I can do before the next session, with a progress meter, so I know what is left. *(accounts, play_sessions, quests, downtime, items, player_characters)*
- A "Ready" card shows right under the header on the player dashboard.
- Rows appear only when they apply: answer the RSVP for the next session, turn in N quests, spend points on a live downtime action you can afford, level up (U135), sell junk, and claim starting equipment.
- Character-info rows nudge the player to finish the sheet: choose class, species and background; set level, HP and AC; set ability scores; write a description. The ability-scores row ("Set your ability scores") shows while any of the six is blank and names the missing ones; it links to the edit form and never shows as done. Up to two character-info rows show at once.
- Each row links to the card or page that does the work. The counts match the existing cards, because the card reuses their helpers.
- A done row shows a tick and text, not colour only.
- The card shows "N of M done" with a meter.
- When every row is done, it shows "Ready for <session title>" with a short celebration. Reduced motion shows no animation.
- The card hides when the club has no upcoming session and no row applies.
- Works on a phone at 390 px. No inline style. No new model.

