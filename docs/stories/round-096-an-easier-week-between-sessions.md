## Round 96: an easier week between sessions (2026-12-18)

A player gets through the week between two sessions faster. The session page shows what each character got. The to-do list sends each row to the right page and lists level choices and rumours. After a job, the app shows the next step. The sheet shows the next achievement, and the dashboard shows the club goal. Everything stays club scoped, and coins and items never move between characters.

**U585 The to-do list sends me to the right page, and lists level choices and rumours.** As a player, I want each to-do row to open the page where I do it, so that I finish my list fast. *(accounts, character_build, play_sessions)*
- Bug: the "Level up" row opens the character sheet at the level-up form, not the edit form.
- A "Make your level choices" row shows when the character has open level choices. It links to the choices page. It is done when no choice is open.
- A "Pick a rumour to chase" row shows when the club has open rumours and the member marked none. It links to the rumour board. It is done once the member marks one.
- "Rumours" is in the side menu for members when the sessions feature is on.
- The character switcher count matches the list.

**U586 The session page shows what each character got.** As a player, I want to see what my character got from a session, so that I know what to spend and what to sell. *(play_sessions, ledger, downtime)*
- A session with an active wrap-up shows a "What you got" section. It lists coins, items, XP and downtime points per character.
- A player sees only their own characters. A GM or club admin sees every character.
- A session with no wrap-up, or an undone wrap-up, shows no section.
- The dashboard "Last session" card shows one line with my character's haul and links to the section.
- The page adds a fixed number of queries, not one per character.

**U587 Achievements show the next one, and count downtime jobs and goal gifts.** As a player, I want to see the next achievement and how close I am, so that I have a goal between sessions. *(achievements, downtime, goals)*
- The sheet card shows, for each group, the first achievement not yet earned, with "have of need" and a meter.
- A rule with no count, such as "First magic item", shows its title and description with no meter.
- New Downtime group: "Odd jobs" (1 downtime action) and "Busy hands" (10).
- New Club goals group: "Pitched in" (1 gift) and "Pillar of the town" (5 gifts). Gifts to a goal that was reversed do not count.
- New rules backfill quietly on existing characters, and give no reward.

**U588 After a downtime job or a purchase, the app shows the next step.** As a player, I want the next step after each job, so that I do not go back to the dashboard each time. *(accounts, downtime, quests, shops, wishlist)*
- The downtime result shows "Take another job (N points left)" when the character can afford an action.
- The downtime result and the quest turn-in banner show "Next on your list" with the first undone to-do row. With none left, they say the character is ready for the next session.
- The result page header and button both go back to Downtime.
- Buying an item that the character wished for removes the wish. The message says so.
- The quest banner text stays the same (the flow 3 check reads it).

**U589 The dashboard shows the club goal and who helped most.** As a player, I want to see the club goal on my dashboard, so that I can help it and see my share. *(goals, accounts)*
- With an open club goal, the dashboard shows a card with the goal name, its meter and its percent.
- The card lists the top three helpers and the selected character's own share.
- A "Give" button opens the goal page at the give form.
- With no open goal, or with the goals feature off, the card is hidden.
- With two open goals, the card shows the one nearest to done.