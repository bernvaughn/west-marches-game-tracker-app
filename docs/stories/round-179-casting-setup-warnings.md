## Round 179: casting setup warnings (2026-12-22)

A club admin sees when a casting subclass is set up in a way the app cannot use. A player sees why there are no spells to choose.

**U875 A club admin sees why a casting subclass cannot offer spells.** As a club admin, I want a warning on the subclass Features page and the feature edit page when a casting subclass has no spell list and its class has no spells, or when a level table has a count column the app does not read, so that I can fix the setup. *(spells)*
- A casting subclass with no spell list class and no class spells shows a warning to a club admin.
- A level table column such as "Prepared" shows a warning that names the columns the app reads.
- A correct setup shows no warning.
- The pages change no club data.

**U876 Choose spells says why it has nothing to offer.** As a player, I want Choose spells to say in plain words why no spells are offered, so that I know to ask a club admin. *(spells)*
- A source with nothing to offer shows a reason that names the spell list.
- The reason tells the player to ask a club admin.
- The reason does not show when spells are offered.
