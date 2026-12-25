## Round 259: Make a new action from the goal page (2026-12-25)

A club admin plans a reward without hiding a live action, and a live action asks first.

**U1295 An admin makes a new action from the goal page.** As a club admin, I want a "Make a new action for this goal" button, so that I can plan a reward that does not exist yet. *(goals)*
- The button opens the normal downtime action form.
- The saved action is planned for the goal, and the form returns to the goal page.

**U1296 The new action stays hidden until the goal finishes.** As a player, I want a goal reward to stay hidden, so that the surprise holds. *(goals)*
- The action is held by the goal from its first save.
- It is live when the last gift finishes the goal.

**U1297 Only a club admin on an open goal can make one.** As a club admin, I want others kept out, so that only admins make actions. *(goals)*
- A game master who is not an admin and a player see no button and get a 403.
- A goal that is not open, or a club with downtime off, makes nothing.

**U1298 Planning a live action asks to confirm first.** As a GM, I want a warning, so that I do not hide a live action by mistake. *(goals)*
- The page says "Players cannot start X until the goal finishes."
- An upcoming action, a shop and a quest plan with no extra step.
