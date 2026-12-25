## Round 315: Agents list their award batches (2026-12-25)

**A124 Agents list their award batches.** As a GM, I want my agent to list the award batches it proposed, so that it does not propose the same awards twice. *(agent_access)*
- `list_batches` lists only this connection's batches in this club, newest first.
- It filters by status and refuses an unknown status.
- Rows show no line notes or source notes.
