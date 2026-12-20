## Round 141: Restore a use by spending from a class pool (2026-12-20)

**U796 Restore a use from a class pool.** As a player, I want to spend points or dice from a class pool to get a feature use back. *(character_options, play_tracker)*
- A club admin can set a named pool and an amount from 1 to 30 in the feature editor. A feature cannot spend its own pool to restore a use.
- The uses line shows the cost, for example "1 use, long rest; or spend 5 Sorcery Points".
- The play copy offers a pool with enough left, including a pool from a different source. Undo puts both counts back.

**A112 Agent proposes a pool restore cost.** As an agent, I want to propose a pool restore cost for an option feature so the club admin can approve it. *(agent_access)*
- Both feature proposal tools accept a pool key and an amount from 1 to 30. They refuse an unknown pool.
