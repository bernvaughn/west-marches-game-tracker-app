## Map: decisions and stories

Decided: maps stay very basic. No art. A club can have several hex maps (for example one per world). Storage is kept simple, and tiles are drawn with plain colors and symbols. A map grows without limit in every direction. Its first tile, "safe town", sits at position 0,0, and other tiles are placed by their position relative to it. A tile with nothing defined on it shows blank. Game masters see the whole map; players see only the tiles their characters have visited and the locations they have found (M16).

**M1 Several maps.** As a game master, I want to create more than one hex map for my club so that each world gets its own map. *(map)*

**M2 Unlimited growth.** As a club admin, I want maps to grow in size indefinitely, with "safe town" at 0,0 and locations added at any other position, so that exploration is never boxed in. Tiles with no location or encounter appear blank. *(map)*

**M3 Several locations per tile.** As a game master, I want more than one location on a tile (for example a town and some nearby ruins), and I want each tile to show how many locations it holds. *(map)*

**M4 Mark locations.** As a game master, I want to give a location a name, a color, and a symbol so the map shows what is there at a glance. *(map)*

**M5 Player notes and GM notes.** As a game master, I want separate player notes and GM notes on every location, so I can leave tips for other game masters while players who can see the location (M16) see only the player notes. *(map)*

**M6 Record encounters.** As a game master, I want to add encounters to a location during play and afterwards, noting what the players ran into and what they did, so the map is a record of places players could return to. Players see a location and its encounters only once a character they are viewing the map as has found it (M16); visiting the tile is not enough. *(map)*

**M7 Track visits.** As a game master, I want to record which characters have been to which tiles, picking several characters at once for a party. *(map, player_characters)*

**M8 Player map.** As a player, I want to look at the digital map for my club and choose some or all of my own characters to see where they have been, so I can look back and find where something happened. *(map, player_characters)*
- The map starts filtered to the character selected in the top bar (U22).
- I can change the filter to any of my characters, one or several. This overrides the top-bar selection on the map only; it does not change the character I act as elsewhere.
- With several characters picked, I see every tile any of them visited and every location any of them found.
- Game masters and club admins who own characters can filter the same way, alongside the views in M10.

**M9 Print the map.** As a game master or player, I want to print the map I can see, to bring to the table. A player prints the view for the characters they selected in M8. *(map)*

**M10 Two views for game masters.** As a game master, I want to see and print one copy of the map with everything visible and another copy showing only what my players can see, so I can check what they know and put the right map on the table. For the players' copy I pick the group of characters that make up the party, the same way a player picks theirs in M8. *(map, player_characters)*

**M11 Target level.** As a game master, I want to set a target level on a location, in bands of two challenge ratings (CR 1-2 up to CR 19-20), so players and game masters know roughly how strong it is and how much XP to award the party for discovering it and for exploring it. The app shows the XP amounts; it does not track anyone's XP. *(map)*

**M12 Ask for credit.** As a player, I want to ask for a tile to be marked visited, or for a location to be marked discovered, explored, or found (M16), by one or several of my characters, based on how a session went. The game master or club admin approves or declines, much like an item request. Nothing is declined automatically, so a character left out of a credited group by mistake can be added by asking. *(map, player_characters)*
- A player can ask about an unfound location shown as "?" on a visited tile (M16) by picking that placeholder, without learning anything more about it. The usual ask is a found mark or explored credit; discovered credit is for a character left out of the first group by mistake.
- Players cannot ask for first discovery. A location nobody has discovered yet does not appear at all, and only a game master or club admin records its first discovery (M14). A player who thinks it was missed tells the game master, for example through a message (U13).

**M14 Discovered or explored.** As a game master, I want to record which characters discovered a location and which explored it, so the XP for each is clear. Only the first group to discover a location gets discovery credit, and only one group gets explored credit, which can be a different group that comes later if the first failed or avoided it. Later characters who visit are not added to either. A game master or club admin can correct either credited group, adding or removing characters. Recording either also marks the tile as visited for those characters. *(map, player_characters)*

**Parties.** A "party" is not a record. It just means the list of characters I pick for a given day or action (M7, M10, M14). We do not track sessions or who played in them, though that may change later.

**M15 Where to go back.** As a player, I want the map to clearly mark locations my characters have found that nobody has explored yet, and to show each location's target level, so we can see which places to return to once we are stronger. Everyone who can see a location sees the characters credited with discovering and exploring it. *(map)*

**M16 Hidden until found.** As a game master, I want a location to stay hidden from players until a character they are viewing the map as has found it, even when that character has visited the tile, so the map does not give away what is still out there. *(map, player_characters)*
- A character has found a location if it is credited with discovering or exploring it (M14), or if it has a found mark. A game master or club admin can give one or several characters a found mark on a location. It gives no XP and does not change either credited group; it only lets those characters see the location. This covers characters who arrive after another party already discovered or explored it. Found marks can be removed to correct mistakes.
- On a tile the viewer's characters have visited, a location that someone has discovered (any character, from any player, holds discovery credit) but that the viewer's characters have not found shows as an unnamed "?" placeholder. It reveals only that something is there: no name, symbol, notes, encounters, target level, or credited characters. Players can ask for credit on it (M12).
- A location that nobody has discovered yet is left out completely, with no placeholder.
- A tile's location count (M3) counts the found locations and the "?" placeholders the viewer can see, never undiscovered ones. A visited tile whose locations are all undiscovered looks like an empty visited tile.
- Game masters and club admins see every location in their full view, and their players' view (M10) follows this same rule for the characters they pick.
- Printing (M9) follows the same rule as the screen, placeholders included.

**M13 XP table.** As a club admin, I want the XP amounts for each target level to be editable for my club, starting from the West Marches table, so a club can use its own numbers. *(map)*

The default table, as you gave it:

| Target level | Discovering | Exploring |
|---|---|---|
| CR 1-2 | 75 | 225 |
| CR 3-4 | 200 | 400 |
| CR 5-6 | 2,825 | 8,475 |
| CR 7-8 | 5,000 | 15,000 |
| CR 9-10 | 7,500 | 22,500 |
| CR 11-12 | 9,000 | 27,000 |
| CR 13-14 | 10,000 | 30,000 |
| CR 15-16 | 13,750 | 41,250 |
| CR 17-18 | 17,500 | 52,000 |
| CR 19-20 | 22,500 | 67,500 |

Worth checking against your source: CR 5-6 jumps from 400 to 2,825, and most rows are exactly 3 times discovering (CR 3-4 is 2 times, CR 17-18 is 52,000 rather than 52,500). Because M13 makes the table editable, a typo is easy to fix later.

Still to settle for the map:

- **Tile grid.** Positions will be hex coordinates; the exact scheme is a design detail for later, not a story.

