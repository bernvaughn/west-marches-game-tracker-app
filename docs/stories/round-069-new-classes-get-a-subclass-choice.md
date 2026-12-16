## Round 69: new classes get a subclass choice (2026-12-16)

**U408 New classes get a subclass choice.** As a club admin, I want a class I add to get the feature "<Class> Subclass" at level 3 with a subclass choice, so players can pick a subclass without extra setup. *(character_options)*
- It is made by the site form, an agent proposal and a bundle, with the class's edition.
- Adding the first subclass to a class with no subclass choice makes it too.
- I can change its level, rename it or turn it off. A turned-off choice is not added again.
- SRD classes keep exactly one subclass choice per edition.

**U409 A subclass choice shows only with a subclass.** As a player, I want the subclass choice to show only when my class has an active subclass for my edition, so I do not see a choice I cannot make. *(character_build)*
- No feature row, open choice or "choices to make" notice shows until the class has a subclass.

**U410 Catch-up for existing classes.** As a site admin, I want a command that adds the subclass choice to existing classes, so a custom class such as Pugilist works. *(character_options)*
- `seed_subclass_choices` is a dry run until `--apply` and is safe to run twice.

**A83 Agents' new classes get the subclass choice.** As a club admin's agent, I want a class I propose to get the subclass choice, and undo to remove it, so I need no extra proposal. *(agent_access)*
- The review page shows a "Subclass choice" row.

