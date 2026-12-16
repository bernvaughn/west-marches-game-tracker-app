## Round 28: sessions have no game master (2026-11-27)

**P23 Sessions have no game master.** As a club admin or game master, I want sessions to stop carrying a game master, so scheduling is simpler and any game master can run any session. *(play_sessions)*
- A play session no longer has a game master field; the session form and the game master admin column are gone.
- Session reminder, cancel, and change emails (E5) no longer name a game master.
- The game master digest (E7) is retired; old digest unsubscribe links show a "no longer sent" page.
- The `is_game_master` permission on members is unchanged: game masters still run sessions and see game master pages.

