## Round 175: Club goals in the MCP (2026-12-22)

**U870 A GM plans what an open goal will open.** As a GM, I want to plan the rewards of an open goal ahead of time, so that the club gets them the moment the goal finishes. *(goals)*

- I can add a closed shop, a quest, a downtime action or a hidden map location to an open goal.
- I can remove a planned reward while the goal is open or closed.
- Players do not see a planned reward anywhere before the goal finishes.
- A planned quest or downtime action does not open on its start date.

**U871 Planned rewards open when the goal finishes.** As a player, I want the gift that finishes a goal to open its rewards at once, so that the club sees the payoff without waiting for a GM. *(goals)*

- The gift that finishes the goal opens every planned reward at once, with no GM step.
- The giver's message names what opened.
- The goal page lists the opened rewards for everyone.
- The GM can still open more rewards by hand.

**A119 Agents read club goals.** As a club member, I want my agent to read the club's goals, so that it can answer questions about them. *(agent_access)*

- My agent lists the club's goals and reads one goal: name, description, building, street position, needs, progress, status and rewards.
- My agent sees planned rewards only when I am a GM or club admin.

**A120 Agents propose a goal or a change to an open goal.** As a GM, I want my agent to propose goals and goal changes, so that a club admin can review them. *(agent_access)*

- My agent proposes a new goal with its needs and planned rewards.
- My agent proposes a change to an open goal.
- A club admin approves or rejects it on the Proposed changes page, and can undo it.

**A121 Agents propose a goal and its unlocks in one bundle.** As a GM, I want my agent to propose a goal with the things it unlocks in one bundle, so that one approval sets up all of it. *(agent_access)*

- One bundle holds a goal and the shop, quest or downtime action it unlocks.
- A planned reward points at a sibling by temp id, or at an existing one by id or name.
- One approval creates them and links them. The unlock stays hidden until the goal finishes.
