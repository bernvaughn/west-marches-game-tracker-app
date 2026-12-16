## Round 25: RSVP by player, and no repeating sessions (2026-11-26)

Two changes to the play sessions work (round 19) and its emails (round 20). Players answer for themselves, not for a character, so nobody has to pick a character until they actually play. And sessions no longer repeat.

Attendance stays per character. That is the record of who played, and it is what history, the report, and downtime points use.

Rules for every story in this round:

- An answer belongs to one player (a club membership) and one session. A player has at most one answer per session.
- Nothing here changes who can see which sessions, or the club time zone (P11).
- Existing data is kept. Nobody loses a session, an answer, or an attendance record.

**P12 Remove repeating sessions.** As a club admin, I want to schedule sessions one at a time, with no repeat option, so scheduling stays simple. *(play_sessions)*
- The schedule form no longer offers "repeat weekly" or "every two weeks". The "cancel the rest of a series" step is gone, along with the series pages.
- Sessions that were made by repeating earlier stay as ordinary sessions, with the same dates, answers, attendance and recaps. Nothing is deleted or cancelled.
- This replaces P2.

**P13 Say I'm coming, as me.** As a player, I want to say yes, maybe, or no to a session once, for myself, so I do not have to choose a character before the night. *(play_sessions)* *(Changed by P20, round 27: the dashboard card has the answer buttons.)*
- There is one answer per player and session. The session page, the dashboard card and the "next session" card show my answer, and no character is shown or asked for.
- I can change my answer until the session starts. After that only a game master or club admin can, for anyone.
- A game master or club admin can answer for any player in the club, so a player who tells me at the table counts.
- A player with no active character can still answer. A game master or club admin does not need a character to answer either.
- The character sheet no longer shows session answers. It still shows the sessions the character played (P7).
- This replaces P4 and the per-character answers.

**P14 Who is coming, by player.** As a game master, I want the "Who is coming" list to show players, not characters, so I can plan the table. *(play_sessions)* *(Changed by P25, round 31: replaced by a single Answers card with player groups and one Answer for someone form.)*
- The list groups players into yes, maybe, no, and not answered, and shows each player's name. Players who have a character may also show the names of their active characters as a hint. It is a hint only and never counts as a choice.
- This replaces P5 where it listed characters.

**P15 Pick characters when we play.** As a game master, I want to choose which character each player brought when I take attendance, so the record is true even though nobody picked one ahead of time. *(play_sessions, player_characters)* *(Changed by P19, round 27: the game master can add any member.)*
- The attendance page starts from the players who said "yes". Each row shows the player and a tick box for each of their active characters, and none is ticked at first.
- I tick the characters that played. A player may bring more than one. A player with no tick is not marked as having played, so a "yes" who did not turn up does not count.
- I can also add a player who never answered, and tick their characters, as before.
- *(Changed by P19, round 27: the game master can add any member.)*
- A player may use a "Bringing this character" button on the session page once it has started, and until I confirm attendance. It only pre-ticks that character for me, and I can untick it. It locks nothing and records nothing by itself.
- Everything else about attendance (P6) stays: corrections are recorded with who and when, dead and archived characters are never offered, and only characters that played count in P7 and P8.
- Downtime points for attending (P9) are awarded per character that played, as now.

**P16 Keep existing answers.** As a club admin, I want answers that players already gave for characters to carry over, so nobody has to answer again. *(play_sessions)*
- Each player's per-character answers for a session become one answer for that player. If all the player's character answers agree, that answer is kept. If they disagree, the most recent answer wins.
- The change runs once, in one step, and is safe to run twice. A short report says how many answers were merged and how many players had mixed answers.
- Attendance records are not touched.

**P17 Show time zones as EST / EDT.** As a player, I want session times to end with a short zone name such as "7:00 PM EDT", and not "America/New_York", so I can read them at a glance. *(play_sessions, accounts, mail)*
- Every place that shows a session time shows the zone's short name for that date: "EST" in winter and "EDT" in summer for the same club. This covers the session page, the calendar and upcoming list, the dashboard and "next session" cards, the attendance and report pages, and the reminder, cancel, and change emails (E5).
- The club's time zone setting (P11) shows friendly names in its list, such as "Eastern Time (New York)", "Central Time (Chicago)" and "Pacific Time (Los Angeles)", with the current short name beside each, for example "Eastern Time (New York), now EST". The stored value stays the standard zone name.
- A zone with no short name in common use, such as some zones outside North America and Europe, shows its offset instead, for example "UTC+5:30".
- The calendar feed (P3) is unchanged. Phones show times in the viewer's own zone.
- This changes how times are shown only. No stored time changes.

**E12 Reminder emails for players, not characters.** As a player, I want the session reminder and the one-click answer to talk about me and not my characters, so they match the new RSVP. *(play_sessions, mail)* *(Removed by P23, round 28: the game master digest is retired.)*
- The reminder (E5) goes to every member who has not said "no" to the session, and to members who have not answered. It no longer depends on having a character.
- The one-click answer (E6) has three buttons, "Yes / Maybe / No", one set per person. A link answers that one session for that one person. Everything else about it stays: a confirm page before anything changes, expiry at the session start, and no answer by a plain page load.
- The game master digest (E7) listed players by name in yes, maybe, no, and not answered, like P14. *(Removed by P23, round 28: the digest is retired.)*
- This changes E5 and E6 where they mention characters.

