## Round 67: agents set the gold instead of the kit (2026-12-15)

**A82 Agents read and set the gold instead of the kit.** As a club admin's agent, I want to read and set the "gold instead of a kit" amount on class and background entries, so I can set up Option B without typing each amount in site admin. *(agent_access, starting_equipment)*
- `list_starting_equipment` returns `gold_option_cp` (copper, null when only the kit is offered) on each class and background entry.
- Both propose tools, bundle children and `update_pending_proposal` accept `gold_option_cp`. Omitted keeps the amount, null clears it, and a whole number of 1 or more sets it. Other values are refused.
- The review page shows the gold amount before and after, and undo restores it.

