## Round 94: faster game master tools (2026-12-17)

A game master does the work between sessions in fewer clicks. Ctrl+K finds things and offers actions. The GM home shows pinned and recent links. One inbox holds everything that waits for a game master. A session wraps up on one screen, and a game master saves loot parcels. Everything stays club scoped, players never see hidden things, and coins and items never move between characters.

**U570 Ctrl+K finds characters, items, shops, quests and people.** As a game master, I want Ctrl+K to find characters, items, shops, quests and people as well as menu links, so that I can jump to any page without the side menu. *(core, player_characters, items, shops, quests, accounts)*
- Results come from the current club only. They follow the same rules as the pages.
- A person sees only what the matching list page shows them. If a player cannot open a list page, players get no results of that kind.
- Search matches names only, ignoring case, from 2 characters, with 5 results per kind. Menu links still show first.
- The results can be chosen and opened by keyboard.

**U571 Ctrl+K offers GM actions for a character.** As a game master, I want Ctrl+K to offer actions such as "Award loot to Aria", so that I can start a common job without opening the character first. *(core, player_characters, ledger)*
- Actions show only to a game master or club admin. A player sees none.
- An action is a link to a page that exists. It never writes anything by itself.
- Actions only cover characters in the current club.

**U572 The GM home shows pinned links instead of every tile.** As a game master, I want the GM home to show my pinned links instead of a tile for every page, so that the home page is calm and shows what I use. *(core)*
- The tiles that repeat the side menu are gone. The checklist stays.
- A game master pins and unpins a link, at most 12. Pins belong to that membership on the server.
- With no pins, "Pinned" shows the links that have a keyboard shortcut, under the heading "Suggested".

**U573 The GM home shows my recent links.** As a game master, I want the GM home to show the pages I opened last, so that I can go back to my work in one click. *(core)*
- The list holds the last 6 distinct pages in this club, newest first. The GM home itself is never recent.
- The list is kept in the Django session, so it is per browser.
- Each game master sees only their own recent links.

**U574 One review inbox lists everything that waits for a GM.** As a game master, I want one inbox for messages, map requests, downtime point requests, agent batches, proposed changes, proposed items and player items, so that I do not visit seven lists. *(core, mail, map, downtime, agent_access, items, player_items)*
- The inbox is for a game master or club admin. Each source shows only to the people who may decide it today.
- It lists waiting items only, oldest first, with filters by kind and a preview of the selected row.
- The existing lists, award pages and approvals dropdown stay. The dropdown gets an "Open the inbox" link.
- A decision uses the existing decision code of each kind. It adds no new way to approve.

**U575 Approve and reject from the inbox by keyboard.** As a game master, I want to move through the inbox and approve or reject with keys, so that I clear the queue fast. *(core)*
- `j`/`k` or the arrows move, `a` approves, `r` rejects with an optional reason, and `o` opens the full page.
- An item that needs more than yes or no has no keyboard approve. `o` opens its page.
- For messages, approve sets "Handled" and reject sets "Closed". A message that asks for a grant opens its page instead.
- A row that another game master already decided shows that, and the keys do nothing to it.

**U576 Wrap up a session on one screen.** As a game master, I want attendance, loot, XP, downtime points, map visits and the recap in one form, so that I finish a session with one save. *(play_sessions, ledger, downtime, map)*
- Each part is optional. An empty part changes nothing. Only characters that attended can get awards.
- XP stays the plain `Character.xp` field. The wrap-up adds one amount to every attendee, with an optional amount per character.
- The screen shows the automatic attendance downtime points next to the points field, so the GM does not pay twice by mistake.

**U577 A wrap-up pays once, and one undo takes the awards back.** As a game master, I want a wrap-up to pay only once and to undo it in one step, so that a double click or a mistake costs nothing. *(play_sessions, ledger)*
- A one-time form token stops a second save from paying again. Each session has one active wrap-up. After an undo, the GM can wrap up again.
- One undo reverses loot, downtime points and XP through the ledger. Attendance, the recap and map credit stay.
- Undo is all or nothing. If a character spent the coins, items or points, nothing changes and the message names the character.

**U578 A GM saves loot parcels.** As a game master, I want to save a set of coins and items with a name such as "Goblin cave, tier 1", so that I can reuse a common reward. *(items, ledger)*
- A parcel belongs to one club. A game master or club admin of that club manages it.
- A parcel holds coins and any number of the club's items that are not retired, each with a count.
- A game master renames or deletes a parcel. Awards already given stay.

**U579 A GM fills an award from a loot parcel.** As a game master, I want to pick a loot parcel when I give an award, so that I do not type the same loot again. *(items, ledger, play_sessions)*
- A parcel only fills the form. The game master edits the values before saving.
- The award checks coins and items again when it saves.
- Editing or deleting a parcel changes no past award.
