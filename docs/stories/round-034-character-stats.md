## Round 34: Character Stats (2026-12-04)

A page every player can open that shows how the club's characters compare. It helps game masters and club admins see who is poor and needs more loot, or who is rich and needs dearer things to buy. It helps new players pick which character to play next. It reads existing data and changes nothing. The map and the ledger stay as they are.

Owner decisions (2026-12-04):
- Alive and not archived characters only, in the viewer's club only.
- On the three private cards (U175, U176, U177), players see character names and the ranking, but not amounts. Game masters and club admins see names and amounts.

**U174 A Character Stats page for everyone.** As a player, I want a Character Stats page showing how the club's characters compare, so I can see which characters are in play and which kind to try next. As a game master or club admin, I want the same page, so I can shape loot and shops. *(player_characters, accounts)*
- Every signed-in member of the club can open it: players, game masters and club admins. It shows only that club's characters.
- It appears as a "Character stats" entry in the side menu's Characters group, and as a top-bar shortcut (U58, U59) with its own icon, placed after Map for now. How the top bar is arranged as it fills up is a separate story for later (see Later).
- The page is a set of cards in the dashboard's card style, one per stat, each with a title and a short line saying what it counts.
- A character counts only if it is alive (no date of death) and not archived. Characters owned by game masters count like any other.
- A card with nothing to show says so in a clear empty state.
- Ties share a rank and are shown in name order. A "top 10" shows more than 10 rows only if the tenth place is tied, and then it shows all tied characters.
- Stats are worked out when the page opens. Nothing new is stored.
- The page shows character names only. It never shows a player's name or email (U15).
- Players do not get links to other players' character sheets (U17). Game masters and club admins get links.

**U175 Richest characters by coins.** As a game master, I want to see the 10 characters holding the most coins, so I know who has plenty and who may need dearer things to buy. *(player_characters, ledger)*
- Coins held are the character's coin balance, in copper, shown as gold, silver and copper (U8).
- Players see the names in rank order and no amounts. Game masters and club admins see names and amounts.

**U176 Richest characters by item value.** As a game master, I want to see the 10 characters whose held items are worth the most, so I can see who is carrying a lot of value. *(player_characters, items)*
- A character's item value is each held item's value times the quantity held, added up. Items sold in bundles, such as arrows, are valued per unit from their bundle price.
- It uses the item's full value, not any shop's buy price.
- Players see names in rank order and no amounts. Game masters and club admins see names and amounts.

**U177 Most hoard-y characters.** As a game master, I want to see the 10 characters holding the most different items, so I can see who collects things instead of using or selling them. *(player_characters, items)*
- Count each catalogue item the character holds at least one of, once, however many it has. A stack of 50 arrows is one.
- Players see names in rank order and no amounts. Game masters and club admins see names and the number of different items.

**U178 Most junk for sale.** As a player, I want to see the 10 characters with the most junk on offer in their own shop, so I can find where to shop and see who is clearing out loot. *(player_characters, shops)*
- It counts only characters whose player shop (U64) is switched on and lists at least one item. Characters with no listings are left out.
- The measure is the total base value of the listed junk, at the listed quantities. Each row also shows how many items are listed.
- This is the one card where everyone sees amounts, because anyone can already open these shops (U64).
- Each row links to the shop for everyone, since the shop is public.
- Decided (owner, 2026-12-04): rank by total value, and show the item count beside it.

**U179 Most common species, classes, and combinations.** As a new player, I want to see which species and classes are most common, and which species and class pairs, so I can pick a character the table does not already have plenty of. *(player_characters)*
- Three cards, each a top 10 with the number of characters: species, class, and species with class together. The app calls a character's "race" its species.
- Names are matched ignoring upper and lower case and extra spaces, so "Half-Elf" and "half-elf" count together. The most common spelling is shown. A blank species or class is left out of that card.
- A species picked from the list and one typed by hand count together when the names match.
- These cards show no private information, so everyone sees the same thing.

**U180 Characters by level.** As a game master, I want to see how many characters are at each level, so I can pitch quests and loot at the levels the club actually has. *(player_characters)*
- One card shows each level that has at least one character, lowest first, with the number of characters at that level and a simple bar. Levels with no characters are not shown.
- Everyone sees the same thing.

**U181 Players with downtime points to spend.** As a game master, I want to see how many players have unspent downtime points, so I know who might want downtime actions in the next session. *(downtime, accounts)*
- The number is how many players own at least one counted character with a downtime point balance above zero (D1). Each player counts once.
- It also shows the total unspent points across those characters.
- Names are not shown. Everyone sees the same numbers.
- A game master or club admin also sees the card's characters as a list with their points. Players do not.
- Downtime points are not tied to days (A22). The card only says "points".

**U182 Poorest characters by coins.** As a game master or club admin, I want to see the 10 characters holding the fewest coins, so I know who needs more loot in the next session. *(player_characters, ledger)*
- Same coin balance as U175. Only game masters and club admins see this card, so no player is singled out. It shows names and amounts.
- Characters with no coins at all are included.

**U183 Wealth by level.** As a game master or club admin, I want to see the average coins and the average item value at each level, so I can check whether loot is keeping up with levels. *(player_characters, ledger, items)*
- One card lists each level that has characters, lowest first, with the average coins and the average held item value (worked out as in U175 and U176).
- Everyone sees it, because averages hide individuals. A level with only one character is left out, so one person's wealth is not shown.

**U184 Items nobody holds.** As a game master or club admin, I want to see catalogue items that no counted character holds, so I can choose what to stock in shops or drop. *(items, player_characters)*
- The card lists active catalogue items (not retired) with no holders among counted characters, by name, with a count of how many there are in all. It builds on U72.
- Only game masters and club admins see this card.

**U185 Characters with no magic items.** As a game master or club admin, I want to see counted characters who hold no magic items, so I can see who is missing gear. *(player_characters, items)*
- A magic item is one with a magic type (armor, potion, ring, rod, scroll, staff, wand, weapon, or wondrous item). The card lists characters who hold none, by name, with their level.
- Only game masters and club admins see this card.

Settled: the junk card ranks by total value and shows the item count beside it (U178). Nothing is open.
