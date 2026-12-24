## Round 194: GM session day (2026-12-23)

A club session can have several games, each with its own GM. These stories give each GM a table of their own, a wrap-up and recap for that table, guest GMs, an agent tool for a table's whole update, and phone fixes for the GM pages.

**U992 A session has tables, each with its own GM.** As a game master, I want a session to have tables, each with its own GM, so that two GMs can run games in one session without undoing each other's work. *(play_sessions)*
- Every session has a default table with no GM, shown as "Club table". Any GM or club admin runs it.
- Old sessions, their played attendance rows, their wrap-ups and their recap move onto the default table.
- A character sits at one table in a session. An absent row has no table.
- A table is "Draft", "Waiting for a GM" or "Done".
- A club with one game in a session sees the same pages as before.

**U993 Each GM wraps up their own table.** As a game master, I want to wrap up my own table, so that my loot, points and XP do not wait for the other GMs. *(play_sessions, rewards)*
- The wrap-up page lists only the characters seated at my table.
- A second table can be wrapped up after the first. No "already wrapped up" message blocks it.
- Undo of one table takes back only that table's ledger, point and XP entries, and returns the table to Draft.
- Attendance points and RSVP points stay once per character. A table wrap-up never pays them.
- Another GM can see my table but cannot change it. A club admin can.

**U994 A GM adds their table on the day.** As a game master, I want to add my table on the session page on the day, so that I need no set-up beforehand. *(play_sessions)*
- "Add my table" on the session page makes a table with me as its GM.
- The name is optional. A blank name shows "<GM name>'s table".
- A GM has one table per session.
- The GM can remove their table while it has no seats and no wrap-up.
- The Tables section is hidden while the session has only the default table.

**U995 An agent proposes a table's whole update.** As a game master who takes notes, I want my agent to propose my table's whole update, so that I only check it and confirm it on the site. *(agent_access, play_sessions)*
- `propose_session_update` takes who played, XP, downtime points, coins, catalogue items and the recap for one table.
- It makes one pending update. It writes no attendance, ledger, point or XP entry until a GM approves it on the site.
- A table has one pending update. A second proposal is refused and names the pending one. A repeat idempotency key returns the first update.
- The GM opens the update in the wrap-up form, can change any line, then picks Approve, Send back with a note, or Reject.
- `get_session` lists the tables with their state, recap, characters and pending update.

**U996 Each table has its own recap.** As a game master, I want a recap for my table, so that the club reads what happened in each game. *(play_sessions, newsletter)*
- The recap form edits the recap of one table.
- The session page shows each non-empty recap under its GM's name, or under "Club table" for the default table.
- The newsletter and the last-session card read every table's recap.
- A session with one table looks as it did before.
- GM notes stay private on the session.

**U997 A wrap-up keeps a draft on the device.** As a game master on a phone, I want the wrap-up to keep a draft on my device, so that a reload does not lose my work. *(play_sessions)*
- The form fields are saved on the device as I type and come back after a reload.
- A banner says "Draft restored" and has a Discard button.
- The draft is kept per table and per user, for 7 days.
- The draft is cleared on a successful save or on "Discard draft".
- The draft never holds the CSRF token, a password or a file.

**U998 Save stays in reach on long GM forms.** As a game master on a phone, I want Save to stay in reach on long forms, so that I do not scroll to the bottom to save. *(player_characters, downtime, items)*
- Award loot, award downtime points and the item form have a Save bar that stays in view.
- The bar reuses the shared save bar component.
- The bar hides no field and no error message at 320, 390 and 1280 wide.
- Club settings keeps the save bar that it has.

**U999 A session day card on the GM's dashboard.** As a game master, I want a Session day card on my dashboard, so that I see what is left to do for my table. *(accounts, play_sessions)*
- The card shows today's session, else the latest ended session within 14 days that has a table not Done.
- My table comes first, with Take attendance, Wrap up and Recap in that order, each marked Done or Not done.
- Each other table has one line with its state.
- GMs and club admins see the card on the club home. A guest GM with an open table sees it on the player dashboard.
- The card is hidden when the sessions feature is off.

**U1000 Attendance with big rows, per table.** As a game master on a phone, I want attendance for my table with big rows, so that I tick the right characters fast. *(play_sessions)*
- The page lists the characters who said yes and are not seated at another table.
- A tick seats the character at my table.
- A tick for a character seated at another table is refused, and the message names that table's GM.
- The whole row is the tap target and each checkbox has a real label.
- "Mark everyone who said yes" ticks the character each player named, and flags players who named none.

**U1001 GM tables read as cards on a phone (session day).** As a game master on a phone, I want the GM tables to read as cards, so that I need no sideways scroll. *(agent_access, player_items, downtime, ledger)*
- Proposed items, player items to review, downtime actions and loot parcels show each row as a card below 576px.
- Each value in a card has its column name as a label.
- No page scrolls sideways at 320 and 390 wide.
- The tables look the same as before at 1280 wide.

**U1002 Club settings has a Save in each section.** As a club admin on a phone, I want a Save button in each section of club settings, so that I can save without a scroll to the end. *(accounts)*
- Each folded section ends with a Save button.
- Each button submits the whole form, so a change in another section is saved too.
- Club settings stays one form with its one save bar.
- The sections stay closed on open below 576px.

**U1003 A guest GM runs one table for one session.** As a game master, I want to name a player as the guest GM of one table, so that they can run one game without GM rights in the club. *(play_sessions)*
- A GM or club admin names a player as the guest GM of one table in one session.
- The guest can take attendance, fill the wrap-up and write the recap of that table only.
- The guest's wrap-up saves as "Waiting for a GM". Nothing reaches a character until a GM or club admin approves it. The guest cannot approve it.
- The guest cannot give a reward to their own character.
- The guest gets a refusal on every other GM page, and the rights end when the table is Done.

**U1004 A guest GM's agent files their table's update.** As a guest GM, I want my agent to file my table's update, so that I can work from my notes as other GMs do. *(agent_access)*
- A guest GM can connect an agent while they hold an open guest table.
- The connection allows only `whoami`, `describe_mcp`, `get_session` for that session and `propose_session_update` for that table.
- Every other tool refuses with a plain sentence.
- An update from a guest's connection needs a GM or club admin to approve it.
- The connection stops working when the table is Done.
