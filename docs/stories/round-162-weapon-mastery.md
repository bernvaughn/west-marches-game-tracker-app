## Round 162: Weapon Mastery (2026-12-20)

**U850 A feature's pick count follows its level table.** As a club admin, I want a feature's pick count to follow the first column of its level table, so that a Fighter gets 3, 4, 5 and 6 weapon masteries at levels 1, 4, 10 and 16. *(character_options, character_build)*

- A feature can take its count from a level table instead of a fixed number.
- A table count needs a choice kind other than subclass, a count of 0, and a table whose first column holds whole numbers from 0 to 10.
- A character gets as many slots as the table row for their class level gives, and a pick in a slot past that is refused.
- A timed choice keeps a fixed count of 1.

**U851 A player picks the weapon kinds their character has mastered.** As a player, I want to pick the weapon kinds my character has mastered, so that my sheet lists them. *(character_build)*

- The choices page shows one slot for each mastery the class level allows.
- A pick can be changed later, and a new level adds slots.
- A slot that the level table no longer gives is not shown.

**U852 The sheet and the play copy show each weapon mastery with its property.** As a player at the table, I want each mastered weapon to show its mastery property, so that I do not look the rule up. *(character_build, play_tracker)*

- The sheet lists each mastered weapon kind with its property text.
- The play copy shows the same list.
- A weapon kind with no pick is not listed.

**U853 A club admin sets up a weapon mastery choice on a feature.** As a club admin, I want to set up a weapon mastery choice in the feature form, so that I do not need a developer. *(character_options)*

- The feature form offers a count kind of fixed number or level table.
- The form shows the same errors as the rules for a bad table.
- The form preview shows the count at each level.

**A117 An agent proposes a weapon mastery choice or a table pick count.** As an agent, I want to propose a feature with a table pick count, so that a club admin can approve it. *(agent_access)*

- The feature tools accept a count kind of fixed or table.
- A bad table count returns the same errors as the form.
- An admin sees the count kind in the proposal review.

**U854 SRD Weapon Mastery features come set up for picks.** As a club admin, I want the SRD Weapon Mastery features to arrive ready for picks, so that players can use them at once. *(character_options)*

- The Fighter, Barbarian, Paladin, Ranger and Rogue mastery features use a level table count.
- Existing clubs get the change without losing picks.
- A feature that an admin edited is left as the admin set it.
