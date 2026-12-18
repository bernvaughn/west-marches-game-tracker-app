## Round 113: session rewards (2026-12-18)

Nine stories make the app expect loot, XP and downtime points for every session a character plays. Players ask for what is missing. Game masters grant it or decline it with a note.

**U699 Every session a character plays tracks loot, XP and downtime points.** As a player, I want the app to expect loot, XP and downtime points for each session my character played, so that nothing I earned is forgotten. *(rewards)*
- Each reward is Open, Requested, Awarded or Nothing to record.
- A reward counts as Awarded when a wrap-up, attendance points, an award, a grant or self-added XP covers it.
- Sessions that start before the rewards cut-off are not tracked.
- When downtime is off, downtime points are not tracked.

**U700 Get a notice when a reward request is answered.** As a player, I want a notice when a game master grants or declines my reward request, so that I know what happened. *(rewards)*
- A grant tells me what I got.
- A decline shows the game master's note.

**U701 Ask for rewards earned in play.** As a player, I want to send a request with items, coins, XP and downtime points, so that the game master can record them. *(rewards)*
- I pick the session and which rewards I ask for.
- I add items from the catalogue or type an item that is not in it.
- I can leave XP or points empty to ask for what the table got.

**U702 Check your rewards from the last session.** As a player, I want a page that shows each reward for each session I played, so that I see what is still missing. *(rewards)*
- Each session shows loot, XP and points with their state.
- I can mark a reward as nothing to record.
- A declined reward shows the note.

**U703 Ask for items earned before joining the app.** As a player, I want to ask for items my character earned before it joined the app, so that the sheet is complete. *(rewards)*
- The request needs no session.
- I can hide the prompt when it does not apply.

**U704 See who is missing loot, XP or points after a session.** As a game master, I want a list of the characters with open rewards for a session, so that I can follow up. *(rewards)*
- The session page lists each character who played, with the state of each reward.
- Open and requested rewards stand out.

**U705 Grant a reward request from a pre-filled sheet.** As a game master, I want a sheet pre-filled from the request, so that I can grant it in one step. *(rewards)*
- The sheet shows items, coins, XP and points from the request.
- I can change any amount before I grant it.
- I can undo a grant.

**U706 Decline a reward request with a note.** As a game master, I want to decline a request and say why, so that the player understands. *(rewards)*
- The note is required.
- The player sees the note in a notice.

**U707 Add open reward requests to the wrap-up loot.** As a game master, I want open requests for a session in the wrap-up loot, so that I record them with the rest. *(rewards)*
- The wrap-up lists open requests for the session.
- A request handled in the wrap-up becomes Awarded.
