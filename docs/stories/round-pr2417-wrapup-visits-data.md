## Round PR 2417: wrap-up visits data

**U2417 A table update carries the tiles the table visited.** As a game master, I apply a table update that lists visited tiles. Everyone who played gets a visit on each tile. *(map, sessions)*
- Applying the update records a visit on each tile for every character who played. Visits that exist stay as they are.
- A guest GM's update records no visit until a GM applies it.
- With the map off, or with a map of another club or an archived map, the update is refused with a plain sentence.
- A connected agent sends the tiles with `propose_session_update` and gets the same result.
