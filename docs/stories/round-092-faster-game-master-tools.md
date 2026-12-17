## Round 92: faster game master tools (2026-12-17)

A game master does the work between sessions in fewer clicks. Ctrl+K finds things and offers actions. The GM home shows pinned and recent links. One inbox holds everything that waits for a game master. A session wraps up on one screen, and a game master saves loot parcels. Everything stays club scoped, players never see hidden things, and coins and items never move between characters.

**U549 Ctrl+K finds characters, items, shops, quests and people.** As a game master, I want Ctrl+K to find characters, items, shops, quests and people as well as menu links, so that I can jump to any page without the side menu. *(core, player_characters, items, shops, quests, accounts)*
- Results come from the current club only. They follow the same rules as the pages.
- A player never sees a hidden character, item, shop, quest or person in the results.
- The results can be chosen and opened by keyboard.

**U550 Ctrl+K offers GM actions for a character.** As a game master, I want Ctrl+K to offer actions such as "Award loot to Aria", so that I can start a common job without opening the character first. *(core, player_characters, ledger)*
- Actions show only for a game master. A player sees none.
- An action opens the form for that character. It does not save anything by itself.
- Actions only cover characters in the current club.

**U551 The GM home shows pinned links instead of every tile.** As a game master, I want the GM home to show my pinned links instead of a tile for every page, so that the home page is calm and shows what I use. *(core)*
- The tiles that repeat the side menu are gone. The checklist stays.
- A game master pins and unpins a link. Pins belong to that game master in that club.
- A new game master sees a short default set of pins.

**U552 The GM home shows my recent links.** As a game master, I want the GM home to show the pages I opened last, so that I can go back to my work in one click. *(core)*
- The list holds only pages in the current club that the game master may open.
- The list is short and shows the newest page first. It has no duplicates.
- Each game master sees only their own recent links.

**U553 One review inbox lists everything that waits for a GM.** As a game master, I want one inbox for messages, map requests, downtime point requests, agent batches, proposed changes, proposed items and player items, so that I do not visit seven lists. *(core, messaging, map, downtime, agent_access, items, player_items)*
- The inbox lists only what the game master may decide in the current club.
- It has filters by kind and a preview of the selected row.
- A decision uses the existing decision code of each kind. It adds no new way to approve.

**U554 Approve and reject from the inbox by keyboard.** As a game master, I want to move through the inbox and approve or reject with keys, so that I clear the queue fast. *(core)*
- Keys move the selection and approve or reject it. The page lists the keys.
- A reject asks for the reason when the kind needs one.
- A row that another game master already decided shows that, and the keys do nothing to it.

**U555 Wrap up a session on one screen.** As a game master, I want attendance, loot, XP, downtime points, map visits and the recap in one form, so that I finish a session with one save. *(play_sessions, ledger, downtime, map)*
- Each part is optional. An empty part changes nothing.
- Only characters that attended can get awards.
- The screen shows what the save will give before it saves.

**U556 A wrap-up pays once, and one undo takes the awards back.** As a game master, I want a wrap-up to pay only once and to undo it in one step, so that a double click or a mistake costs nothing. *(play_sessions, ledger)*
- A one-time form token stops a second save from paying again.
- One undo reverses all awards of the wrap-up through the ledger.
- Coins and items never move between characters. An undo takes back only what the wrap-up gave.

**U557 A GM saves loot parcels.** As a game master, I want to save a set of coins and items with a name such as "Goblin cave, tier 1", so that I can reuse a common reward. *(items, ledger)*
- A parcel belongs to one club. Only a game master of that club sees and changes it.
- A parcel holds coins and any number of the club's items with a count.
- A game master renames or deletes a parcel. Awards already given stay.

**U558 A GM fills an award from a loot parcel.** As a game master, I want to pick a loot parcel when I give an award, so that I do not type the same loot again. *(items, ledger, play_sessions)*
- Picking a parcel fills the award form. The game master can still change it before saving.
- The award checks coins and items again when it saves.
- The parcel itself does not change when it is used.
