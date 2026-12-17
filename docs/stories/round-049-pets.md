## Round 49: pets (2026-12-12)

This round adds user stories for pets. It is docs only: it changes no code, no templates, and no migrations. A character can own any number of pets and keeps one pet active. Players visit their pets in a corral. They can mark a pet "show to others", and one shared view lists every shown pet. A pet gives a small situational boon, written as text. Game masters award pets and copy them. Players can rename their pets and sell the ones they do not want. It builds on the character sheet (U35), the ledger (U8), death and archive (U138-U147), the game master adjustments (U14), the feature toggles (Round 45, U225, U234-U236), and the side menu (Round 46, U239).

### Rules every story shares
1. **Pets are not items.** A pet is its own record. It is not in the item catalogue, the inventory, shops, stalls, quests, or the ledger's item lines.
2. **One owner.** A pet belongs to one character. A character has any number of pets and at most one active pet.
3. **Each pet is unique.** A pet has a name, a kind, a symbol or a picture, a description, boon text, and a value. Copying makes a new, separate pet (U273).
4. **Boons are text.** The app applies no bonus. The boon is shown on the sheet and in the corral for the table to use.
5. **Who does what.** Game masters and club admins create, award, copy, edit, remove, and reassign pets. Players can rename, activate, show, hide, and sell their own pets.
6. **Selling is a simple exchange.** The pet goes and the character gets a club-set percentage of its value (default 50). It is not through a shop. No player can give or trade a pet to another player yet.
7. **Awards are direct.** Only a game master or club admin awards a pet. There is no ticket item. Quests and downtime actions do not give pets yet.
8. **Death keeps the pet.** If a character dies, the pet stays in the corral. A game master can reassign it.
9. **The toggle.** The pets switch (Round 45) turns all of this off and on. Data is kept (U234).

### Stories

**U270 Pets are their own thing.** As a club admin, I want pets kept apart from items, so a pet is never sold at a shop, turned in to a quest, or lost in a bag. *(pets)*
- Pets have their own pages and their own data. No pet shows in the item catalogue, inventory, shop stock, junk, stalls, containers, or quest and downtime item lists.
- Acceptance: after a pet is awarded, the character's inventory and the ledger's item lines are unchanged.

**U271 What a pet has.** As a game master, I want each pet to carry a name, a kind, a symbol or picture, a description, boon text, and a value, so every pet feels unique. *(pets)*
- Name (required, up to 80 characters). Kind (required, free text such as "squirrel"). Description (optional). Boon text (optional, up to 300 characters). Value (coins in copper, 0 or more, as item values in I1).
- A pet needs a symbol (an emoji, as items in U44) or a picture. See open question 1 for the picture.
- Two pets may have the same name or kind. Each is a separate record.
- Acceptance: a pet with a blank name or kind is refused; a pet with a boon of 301 characters is refused; a pet with value 0 saves.

**U272 Create and award a pet.** As a game master or club admin, I want to create a pet and award it to a character in one step, so a player can have it at once. *(pets)*
- The form has the fields of U271 and a required character. There is no unowned pet (open question 2).
- A character that is dead or archived is refused (U146).
- The pet is owned by that character. If the character has no active pet, the new pet is active (U276).
- Players cannot reach this form. The server refuses a player's request.
- Acceptance: a game master awards a pet; it shows in that character's corral and history (U286); a player's request is refused.

**U273 Copy a pet.** As a game master, I want to copy a pet and award the copy to another character, so two players can each have their own squirrel. *(pets)*
- "Copy" on a pet opens the create form (U272) filled with the same fields. The game master picks the character and may change any field.
- The copy is a new pet with its own history. A change to one pet never changes the other. The copy is not shown to others until its owner ticks it (U279), and it starts inactive unless the character has no active pet.
- Acceptance: copy "Nutkin" to a second character; rename one; the other keeps its name.

**U274 Edit or remove a pet.** As a game master or club admin, I want to edit any field of a pet and remove a pet, so I can fix a mistake or take back a pet that should not exist. *(pets)*
- Editing writes one history entry (U286).
- "Remove" takes the pet out of the corral and the shared view. The record and its history stay, marked removed. A removed pet cannot be edited or sold.
- No coins are paid for a removal.
- Acceptance: a removed pet is gone from the corral and the shared view; its history still lists the award.

**U275 Rename your pet.** As a player, I want to rename my pet, so it has the name my character gave it. *(pets, player_characters)*
- The owner can change only the name. A game master or club admin can change the name too (U274).
- The same limits as U271 apply.
- A dead owner cannot rename (U285).
- Acceptance: a player renames; the new name shows in the corral, on the sheet, and in the shared view; a player cannot change the boon.

**U276 One active pet.** As a player, I want to keep one pet with me at a time, so my sheet shows the pet my character travels with. *(pets, player_characters)*
- A character has at most one active pet. "Make active" on another pet switches it. The old pet becomes inactive.
- The first pet a character gets becomes active. If the active pet is sold or removed, no pet is active until the owner picks one.
- A player can also set "No active pet".
- Acceptance: two pets; switching active leaves exactly one active; selling the active pet leaves none.

**U277 The pet on the sheet.** As a player, I want my character's active pet and its boon on my character sheet, so I remember it at the table. *(pets, player_characters)*
- A "Pet" panel shows the symbol or picture, name, kind, and the boon text. A link goes to the corral.
- The panel shows for a character with no active pet as "No active pet" with a link to the corral, when the character owns any pet. A character with no pets shows no panel.
- Nothing changes any number on the sheet.
- The panel hides when the pets feature is off (U232).
- Acceptance: the boon text shows as written; no ability score, coin, or weight changes.

**U278 The corral.** As a player, I want a corral page listing the pets my character owns, so I can visit them. *(pets, player_characters)*
- It follows the selected character (U22, U25). Each pet shows its symbol or picture, name, kind, description, boon, value, "Active" badge, and "Shown to others" badge.
- Each pet has buttons: Make active, Rename, Show to others (U279), Sell (U281).
- With no pets the page says "No pets yet. Your game master can award one."
- The side menu has a "Corral" link (U239). The top bar does not change.
- Acceptance: a character with 3 pets lists 3; a character with none shows the empty message.

**U279 Show to others.** As a player, I want to mark a pet "show to others", so the club can see it. *(pets, player_characters)*
- Each pet has a "Show to others" switch, off by default. The owner turns it on or off. It saves at once.
- Showing is separate from being active. Any pet, active or not, can be shown.
- Acceptance: switch on; the pet is in the shared view (U280); switch off; it is gone from it.

**U280 The shared view.** As a player, I want one view that lists every pet marked "show to others", so I can see the club's pets. *(pets)*
- One page for the club, in the side menu as "Pets". Every member of the club can open it.
- Each card shows the symbol or picture, name, kind, description, boon, and the owner character's name. It does not show the value (open question 5).
- Sorted by pet name. It is read only.
- Pets of archived characters and removed pets are not listed. A pet of a dead character stays listed, with the "Died <date>" badge of its owner (U143).
- Acceptance: three shown pets of two characters list; an unshown pet is absent; the page has no value.

**U281 Sell a pet.** As a player, I want to sell a pet I do not want, so my character gets coins for it. *(pets, ledger, player_characters)*
- "Sell" on a pet opens a confirm modal: the pet, its value, the club's percentage, the coins the character gets, and the character's name. Confirming sells it.
- The coins are the pet's value times the percentage, rounded down to a whole copper piece. A pet that would bring 0 coins cannot be sold; the button says why.
- The sale is one ledger entry of kind sale, with a coin line and no item line, and a note such as "Sold pet: Nutkin (squirrel), 50% of 10 gp". The pet leaves the corral and the shared view. Its record stays, marked sold, with the coins and percentage.
- The sale is instant. There is no game master approval.
- A character that is dead or archived cannot sell (U285). The server refuses a request sent by hand.
- Acceptance: a pet of 1000 cp at 50% pays 500 cp once; a second request on the same pet is refused; the ledger lists the sale; the pet is gone from the corral.

**U282 The club sets the sale percentage.** As a club admin, I want to set the percentage that a pet sells for, so the club decides how much a pet is worth back. *(accounts, pets)*
- Club settings has a "Pets" section with "Pets sell for ___ % of their value". It is a whole number from 0 to 100. It starts at 50 for every club.
- Only club admins and site admins can change it. It saves with a notice.
- The percentage applies at the moment of sale. A change does not touch earlier sales.
- The section hides when the pets feature is off.
- Acceptance: set 25; a pet of 1000 cp sells for 250 cp; set 0; the Sell button says the sale would pay nothing.

**U283 No shops, no trading, no other awards.** As a club admin, I want pets kept out of every other way of moving things, so the first version stays simple. *(pets, shops, quests, downtime)*
- A pet is not sold, bought, or bartered through a shop or a player stall. No shop percentage applies.
- A player cannot give, trade, or lend a pet to another player.
- A pet is not a quest or downtime reward, and there is no "pet ticket" item.
- Acceptance: no shop page offers a pet; no quest or downtime form has a pet field; the only ways a pet changes owner are U272, U273, and U284.

**U284 Reassign a pet.** As a game master or club admin, I want to move a pet to another character, so I can settle a death or fix a mistake. *(pets)*
- "Reassign" on a pet picks a character of the same club that is living and not archived.
- The pet becomes inactive and not shown. It becomes active only if the new owner has no active pet. The old owner's active slot is cleared if it was this pet.
- It writes one history entry with both characters (U286).
- Acceptance: reassign a pet of a dead character; it shows in the new owner's corral; it is gone from the old one.

**U285 Death and archive.** As a player, I want a pet to stay when its character dies, so nothing is lost until a game master decides. *(pets, player_characters)*
- A dead character's pets stay in its corral. They stay active, shown, and listed as before.
- A dead character's owner can view the corral but cannot rename, switch active, show, hide, or sell. A game master or club admin can still edit, remove, and reassign (U274, U284).
- If a death is undone (U139), the owner can act again.
- An archived character's pets stay with it, hidden from the shared view. Unarchiving brings them back (U145).
- Acceptance: a dead character's player gets a refusal on sell and rename; the game master reassigns the pet.

**U286 Pet history.** As a game master, I want a short history on each pet, so I know where it came from. *(pets, ledger)*
- One entry for each: awarded, copied (from which pet), renamed, edited, made active, shown or hidden, reassigned, removed, sold. Each has who, when, and the old and new values for renames, edits, and reassigns.
- The history shows on the pet's page for game masters, club admins, and the owner.
- The sale's coins are also in the ledger (U281). Other entries are not.
- Acceptance: award, rename, and sell a pet; three entries show in order.

**U287 Pets and the feature toggle.** As a club admin, I want the pets switch to hide all of this, so a club that does not want pets sees nothing. *(accounts, pets)*
- When pets are off: no Corral or Pets link, no sheet panel, no club setting, no award, copy, or sell, and the pet URLs are refused with the "turned off" page (U230).
- Pets, histories, and the sale percentage are kept. Switching pets on again restores the same corral, active pet, and shown marks (U234).
- "Pets" in the Features card (U226) lists open work as "No open work" until the build gives it a count.
- Acceptance: switch off; the corral URL gives the refusal page; switch on; the same pets show.

**U288 Existing clubs on release.** As a club admin, I want existing clubs to see no change except an empty corral, so release is quiet. *(pets)*
- No club has pets on release. The percentage starts at 50.
- The demo club and new club seed data (Round 45, PR 982) may add two or three demo pets so the feature can be seen.
- Acceptance: after release, every club shows "No pets yet" and no existing page changes.

**U289 Phone, keyboard, and screen reader.** As a player, I want the corral and shared view to work on my phone and by keyboard, so I can use them anywhere. *(pets)*
- Cards stack on a phone with no sideways scroll. Every button and switch works by keyboard. The sell modal traps focus and returns it.
- A pet's picture has alternative text (its name and kind). "Active" and "Shown" are words, not colour alone.
- Acceptance: tab through a corral card and sell with the keyboard; the view fits at phone width.

### How the rules meet existing behaviour

| Rule | Existing behaviour | Decision |
| --- | --- | --- |
| Pets are not items | Items live in the catalogue with a ledger line (I1, U3) | A separate record and pages (U270) |
| Selling | Shops buy items at a percentage (S1, U45); stalls (U64) | A separate exchange with its own club percentage; one `sale` ledger entry with no item line (U281, U283) |
| Death | A dead character can still sell junk (U141) and cannot buy (U140) | A dead character cannot sell a pet, so the game master can reassign it (U285) |
| Archive | An archived character is hidden from lists (U144) | Its pets are hidden from the shared view (U285) |
| Awards | Agent awards skip dead and archived characters (U146); game master adjustments (U14) | Direct award only; dead and archived refused (U272) |
| Feature toggle | Pets is one of nine switches (U225, U236) | Everything follows it (U287) |
| Town and top bar | Five top bar links (U238); extras in the side menu (U239) | Corral and Pets go in the side menu only |
| Sheet | Panels follow the toggles (U232) | A Pet panel is added (U277) |
| Agent access (MCP) | Many tools exist | No pet tools (open question 9) |
| Files | The app stores no uploaded files | Picture needs a decision (open question 1) |

### What this changes
- `docs/USER_STORIES.md`: adds Round 49, stories U270 to U289.
- `docs/DATA_MODEL.md`: adds a pets note under player_characters (pet, pet history) and a club sale percentage note under accounts.

### Build status
The pet feature is now built. Demo pets, admin registration, separation tests, and documentation updates are complete.

### Out of scope
1. Code, templates, migrations; the build story.
2. Trading, gifting, or lending between players.
3. Pet tickets and pet rewards from quests or downtime.
4. Any rule that applies the boon (bonuses, dice, stats).
5. Shops that sell pets.
6. MCP tools for pets.
7. Pet picture upload, unless open question 1 says otherwise.
8. Pets that grow, level, die, or have needs.

### Open questions
1. **Picture storage.** The app stores no uploaded files today. Proposal: the first build ships the symbol (emoji); a picture is a later story once file storage exists.
2. **Unowned pets.** A pet always has an owner. Should a game master keep a pool of unowned pets? Proposal: no; copy and award instead.
3. **Undo a sale.** Proposal: a game master can undo a sale. It uses the ledger reversal, and the pet comes back to the old owner.
4. **Dead owners.** Proposal: they cannot sell. The game master reassigns or removes the pet.
5. **Value in the shared view.** Proposal: hidden from other players. The owner and game masters see it.
6. **A pet not for sale.** Proposal: no flag. A value of 0 means no sale.
7. **Many pets.** There is no cap. Proposal: the corral and shared view show 24 per page.
8. **Reassign and showing.** Proposal: a reassigned pet starts hidden and inactive.
9. **MCP.** Proposal: no pet tools now; a later round.
10. **Telling a player.** Proposal: no email and no inbox message when a pet is awarded; it shows in the corral and the pet's history.
11. **Rounding.** Proposal: round down to a whole copper piece.

### Decisions made without the owner
1. Round 49, stories U270 to U289 (main ends at U269).
2. A pet always has an owner; create and copy both pick a character.
3. Picture waits for file storage; the symbol is an emoji.
4. Length limits: name 80, boon 300.
5. The percentage is a whole number 0 to 100, set per club in Club settings, applied at the moment of sale.
6. Sale coins round down; a pet that pays 0 cannot be sold; a sale is instant with one `sale` ledger entry.
7. Dead and archived characters cannot sell, rename, or switch pets; game masters still can.
8. A dead character's pets stay shown; an archived character's pets are hidden from the shared view.
9. No active pet after the active one is sold or removed; the owner picks.
10. A reassigned pet starts inactive and hidden.
11. The shared view hides value; it shows for every club member.
12. Remove keeps the record and pays nothing.
13. Corral and Pets go in the side menu; the top bar does not change.
14. No MCP tools and no award notice.

