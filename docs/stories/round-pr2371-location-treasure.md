# Treasure at a map location

**U2371 Place treasure from the location edit page.** As a game master or club admin, I want to tick loot parcels under "Treasure here" on a location, so that the map shows where treasure waits. *(map)*
- The edit page lists parcels that are not given out. Saving places the ticked ones and clears the unticked ones that were here.
- A parcel placed elsewhere shows "(now at <place>)". A given-out parcel never changes.
- Given-out parcels at the location show as found, with the session and table.

**U237101 Show "Holds treasure" to GMs only.** As a game master, I want a badge on a tile location that holds treasure, so that I know where to look. *(map)*
- A game master sees "Holds treasure". A player and "view as players" do not.

**U237102 Players find no trace of a placed parcel.** As a club admin, I want players to see nothing of a placed parcel, so that treasure stays a surprise. *(map, agent_access)*
- The map pages, the print page, `list_maps` and `get_map_terrain` never show the parcel name or "Holds treasure" to a player.

**U237103 Warn about parcels on starter content.** As a club admin, I want the starter content page to warn about a placed parcel, so that I know deleting keeps the parcel. *(accounts)*
- A starter location or map that holds a parcel shows the warning.
