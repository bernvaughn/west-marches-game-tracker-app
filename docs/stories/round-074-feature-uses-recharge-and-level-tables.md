## Round 74: feature uses, recharge and level tables (2026-12-16)

**U449 A feature shows its uses and recharge on the sheet.** As a player, I want a feature to show how many uses it has and when they come back, so I do not search the description for the number. *(character_build, player_characters)*
- The line reads "3 uses, long rest", "1 use, dawn" or "Long rest" alone.
- The app works the number out from the feature's fixed count, the proficiency bonus or an ability modifier (at least 1). A blank ability score shows "Uses: Wisdom modifier (at least 1)".
- The line shows on screen and in print. A feature with no number fields looks as before.

**U450 A feature shows its values for the character's class level.** As a player, I want a feature to show the row of its table for my level, so I see numbers such as "Energy dice: 6d8" at a glance. *(character_build, player_characters)*
- A class feature uses that class's level, a subclass feature uses the level of its class, and a species or background feature uses the total level.
- Below the first row of the table, no line shows.

**U451 A club admin sets a feature's uses and recharge.** As a club admin, I want to set a feature's uses and recharge on the feature form, so my club's features show them. *(character_options)*
- Uses are a fixed number (1 to 20), the proficiency bonus or an ability modifier. Recharge is short rest, long rest, short or long rest, or dawn.

**U452 A club admin sets a feature's table of values by level.** As a club admin, I want to enter a small table of values by level on a feature, so the sheet shows the row for the character's level. *(character_options)*
- A table has 1 to 12 columns and 1 to 20 rows. Levels are 1 to 20 and rise. A blank value shows a dash.

**U453 SRD features come with their uses, recharge and values.** As a club admin, I want seeded SRD features to carry their uses, recharge and level values, so I do not type them. *(character_options)*
- The seeder fills an existing SRD feature only when all five fields are blank.

**U454 A club admin enters spell slots for a casting subclass.** As a club admin, I want to enter spell slots by level for a subclass such as Eldritch Knight, so players see their slots. *(character_options)*
- A slot table is a level table with columns such as "1st" and "2nd". Slots are never combined across classes.

**A83 Agents read and propose a feature's uses, recharge and level table.** As a club admin's agent, I want to read and propose a feature's number fields, so I can draft features with their numbers. *(agent_access)*
- The same checks as the admin form apply. Old proposals without these fields still undo.

