## Round 114: agents read sessions (2026-12-18)

**A94 Agents read the club's play sessions.** As a game master's agent, I want to list the club's sessions and read one session with who played and the points awarded, so that I can propose awards that match attendance. *(agent_access, play_sessions)*
- `list_sessions` and `get_session` only read, and only this club's sessions.
- Both tools are off when Sessions is off.
- GM notes, RSVPs and emails are never returned.
