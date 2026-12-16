## Round 55: map terrain (2026-12-14)

**M20 Set a tile's terrain.** As a game master or club admin, I want to set or clear one terrain on a tile, so the map shows the land. *(map)*
- The terrains are fixed: forest, plains, hills, mountains, water, swamp and desert. A tile has at most one.
- Only game masters and club admins can set it. A tile with a terrain is stored even with no location.

**M21 See terrain on the map.** As anyone who can see a map, I want each visible tile to show its terrain with a pattern, a name and a legend, so I can tell forest, plains, mountains and water apart. *(map)*
- Hidden tiles reveal nothing about terrain, on screen, in print and in the session pack.
- It fits 390 and 1280 wide.

**M22 Paint terrain on many tiles.** As a game master or club admin, I want to pick several tiles and give them one terrain in one step. *(map)*
- The same step can clear the terrain of the picked tiles.

**A74 Agent reads terrain.** As a game master's agent, I want to list maps and read the terrain of a map window. *(agent_access, map)*

**A75 Agent proposes terrain.** As a game master's agent, I want to propose terrain for several tiles, so a club admin can approve it in one review. *(agent_access, map)*
- A proposal covers up to 200 tiles.

