## Round 150: Character preview (2026-12-20)

**A115 An agent previews a character build without saving it.** As an agent, I want to preview a build so that I can check how its rules work. *(agent_access, character_build)*

- Send class levels, subclasses, origin, scores and choices, or start from a saved character.
- Read the worked sheet, feature uses, spell slots and granted spells.
- Pick active or archived club options. Unknown and other-club IDs give the same error.

**U822 A club admin or game master tries a build.** As a club admin or game master, I want to try a build so that I can check character options. *(character_build)*

- Open Try a build from character options.
- Choose active or archived club options and see the worked sheet.
- Share a link that preserves the input. The form works by keyboard and at 390 and 1280 pixels.

**U823 Preview this option from a class, subclass or feature page.** As a game master, I want to preview an option so that I can see it on a sheet. *(character_options, character_build)*

- A class link starts at level 1.
- A subclass link starts at the level of its subclass choice.
- A feature link selects its source and starts at the feature's level.

**U824 A player asks What if? for their own character.** As a player, I want to try changes to my character so that I can compare builds before deciding. *(player_characters, character_build)*

- What if? opens a preview with the character's current build.
- The preview uses the club's edition, active options and enabled score methods.
- A second class is available when the club enables multiclassing.

**U825 A player tries a build before creating a character.** As a player, I want to try a build first so that I can decide what character to create. *(player_characters, character_build)*

- Open Try a build first from the new-character page.
- Update the preview with a GET form and share the link.
- See AC with nothing worn and HP with fixed gains.

**U826 A preview saves nothing and matches the real sheet.** As a player, I want previews to use the sheet rules so that I can trust the results. *(character_build, spells)*

- The preview runs read-only SQL and creates no rows.
- Equivalent preview and saved builds produce the same sheet, including multiclass slots and feature choices.
- An invalid pick gives a warning that names the feature. The rest of the sheet still shows.
