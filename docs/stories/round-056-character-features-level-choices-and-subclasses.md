## Round 56: character features, level choices and subclasses (2026-12-14)

This round adds user stories for character features, level choices and subclasses. It is docs only: it changes no code, no templates, and no migrations. The sheet shows skills, saving throws, the proficiency bonus, and the features of the character's class, subclass, species, background and feats. A level that asks for a choice prompts the player, and the app records the pick. It is a convenience, not a rules engine. It builds on the sheet (U35), the character options (A70, A71), the SRD credit on spell scrolls (U313), and death and archive (U138-U147). Multiclassing is a separate epic.

### Rules every story shares
1. **A convenience, not a rules engine.** The app adds the ability modifier and the proficiency bonus. It works out feature uses and the level-table row from the feature's number fields only (see Round 74). It does not work out AC, HP, attacks, damage or combined spell slots. Feature text says those.
2. **Summaries, not rule text.** Seeded feature summaries are at most 400 characters, written from the SRD PDF.
3. **SRD only.** Seed content is the SRD 5.2.1 under CC-BY-4.0. A name that is not in the SRD gets no seeded features.
4. **Seeding is explicit.** `seed_srd_features --club <slug>|--all` is a dry run unless `--apply` is given. New clubs get the content when they are created.
5. **Credit is shown.** The SRD credit shows under the features panel.
6. **Proficiency bonus.** It is `2 + (level - 1) // 4`. A blank level counts as level 1 and says so.
7. **Expertise doubles.** A proficient skill adds the bonus once. Expertise adds it twice.
8. **Blank scores show a dash.** A skill or save with a blank ability score shows a dash, not a number.
9. **Features follow level.** Class and subclass features show up to the class level. Species and background features show up to the total level.
10. **Choice kinds.** A choice is a skill, expertise, a feat (by category), a feature option, or a subclass. Each pick has an optional note of up to 200 characters.
11. **Grants.** A feature can grant skill and save proficiencies. They add to the sheet with their source shown.
12. **Owners cannot undo a pick.** The owner makes a pick once. Only a game master or club admin changes or clears a saved pick.
13. **History.** Every make, change and clear is recorded and shown.
14. **Inactive picks stay.** A pick on a feature that is no longer active is hidden and kept.
15. **Subclass by feature.** A subclass is chosen through a class feature. The SRD uses level 3. A class has at most one active subclass-choice feature.
16. **Dead and archived characters.** They show their build but take no new picks.
17. **Club admin content.** Only club admins manage subclasses, feats and features. Others get a 404.
18. **Delete or archive.** Content with no pick can be deleted. Content with a pick is archived.
19. **Notice on screen only.** The "choices to make" notice does not print.
20. **Who sees it.** The new panels follow the sheet's `can_view` rules.
21. **No new toggle.** An empty features panel is hidden. No new club feature switch is added.
22. **Agents.** Agents read the content and the build. They create and update content only through a club admin connection. They never delete, and never make picks or marks.
23. **Limits.** Names are up to 80 characters. Descriptions are up to 4000. A feature level is 1 to 20. A choice count is 0 to 10.

### Stories

**U324 Skills, saving throws and proficiency bonus on the sheet.** As a player, I want the sheet to show my proficiency bonus, six saving throws and 18 skills with their modifiers, so I do not keep a second sheet. *(character_build)*
- Each row shows the modifier and where its proficiency came from.
- A blank level shows "Level not set. Showing level 1." A blank ability score shows a dash.
- Acceptance: a level 5 character with Strength 16 and proficient Athletics shows Athletics +6.

**U325 Mark extra proficiencies by hand.** As a player, I want to mark a skill or save as proficient or expert, so the sheet covers what the app does not model. *(character_build)*
- A mark has a kind (skill or save), a key, a level (proficient or expertise) and a note of up to 200 characters. The Skilled feat is one example.
- A character has one mark per skill or save.
- Acceptance: marking Stealth as expertise doubles the bonus on the Stealth row.

**U326 Features on the sheet.** As a player, I want the features from my class, subclass, species, background and feats listed on the sheet, so I can read what I can do. *(character_build)*
- Each feature shows its source. The panel prints. An empty panel is hidden.
- The SRD credit shows under the panel.
- Acceptance: a level 5 Champion Fighter sees the Champion features up to level 3 and no level 7 feature.

**U327 A notice and a page for choices to make.** As a player, I want a notice and a page for the choices my levels ask for, so I do not lose a pick. *(character_build)*
- The notice shows at the top of the sheet on screen and says how many choices are waiting.
- The page lists each pending slot. A pick can carry a note of up to 200 characters.
- Acceptance: a character with two open slots shows "2 choices to make" and the page lists both.

**U328 Existing characters fill in past choices.** As a player with an older character, I want to fill in the choices for levels I already passed, so the sheet is complete. *(character_build)*
- Slots appear for every past level of the character's class.
- Acceptance: an existing level 4 character shows its pending picks.

**U329 Pick a subclass.** As a player, I want to pick a subclass at the level my class asks for, and see its features, so my build is on the sheet. *(character_build)*
- The pick is a class feature choice. In the SRD it is level 3.
- Acceptance: a level 3 Fighter picks Champion, and the Champion features show on the sheet.

**U330 Correct a pick; history shows it.** As a game master or club admin, I want to change or clear a saved pick, and see who changed what, so a mistake is fixed and traced. *(character_build)*
- The owner cannot change a saved pick. A game master or club admin can.
- The history lists make, change and clear, with who and when.
- A pick on a feature that is no longer active is hidden and kept.
- Acceptance: a player cannot change a saved pick, and a game master's change shows in the history.

**U331 Club admin manages subclasses.** As a club admin, I want to add, edit, archive and delete subclasses of a class, so my club has its own. *(character_options)*
- A subclass has a name (unique per class, ignoring case) and a description.
- A subclass with a pick is archived, not deleted.
- Acceptance: a game master who opens the page gets a 404.

**U332 Club admin manages feats.** As a club admin, I want to add, edit, archive and delete feats, so players can pick them. *(character_options)*
- A feat has a category (origin, general, fighting style, epic boon or other), a prerequisite, a repeatable flag and a description.
- A feat with a pick is archived, not deleted.
- Acceptance: a feat with a pick cannot be deleted and can be archived.

**U333 Club admin manages features, grants, choices and options.** As a club admin, I want to edit the features of a species, class, subclass or background, so the sheet shows my club's rules. *(character_options)*
- A feature has one source, a level from 1 to 20, and a description.
- It can grant skills, saves and tools. It can carry a choice: a kind, a count from 0 to 10, and a choose-from list.
- A feature with an option choice has its own options.
- Acceptance: a subclass choice on a species feature is refused.

**U334 SRD 5.2.1 content for new and existing clubs, with attribution.** As a club admin, I want the SRD features seeded, so my players have a working sheet. *(character_options)*
- It seeds features for the SRD classes, subclasses, species, backgrounds and feats. It matches the club's existing species, classes and backgrounds by name. It never creates one. Exception: it creates a missing Goliath species (catch-up for clubs made before Goliath was a default).
- A non-SRD name gets nothing.
- The command is `seed_srd_features --club <slug>` or `--all`. It is a dry run unless `--apply` is given. New clubs get it at creation.
- Summaries are at most 400 characters.
- The credit reads, word for word as `items.spell_scrolls.SRD_ATTRIBUTION`:
  > This work includes material from the System Reference Document 5.2.1 ("SRD 5.2.1") by Wizards of the Coast LLC, available at https://www.dndbeyond.com/srd. The SRD 5.2.1 is licensed under the Creative Commons Attribution 4.0 International License, available at https://creativecommons.org/licenses/by/4.0/legalcode.
- Acceptance: a dry run changes no data, and a run with `--apply` twice adds nothing the second time.

**U335 New panels and pages work at 390 and 1280.** As anyone using a phone or a desktop, I want the new panels and pages to fit, work by keyboard and print. *(character_build, character_options)*
- They fit 390 and 1280 wide. Every control works by keyboard. The sheet panels print, and buttons do not print.
- Acceptance: the features panel at 390 wide has no sideways scroll.

**A76 Agents read subclasses, feats and features.** As a club admin's agent, I want `list_subclasses`, `list_feats` and `list_option_features`, so I can read the content. *(agent_access)*
- Acceptance: each tool lists the club's active and archived rows.

**A77 Agents read a character's build.** As an agent, I want `get_character` to return a `build` block, so I can see the sheet. *(agent_access)*
- The block has the total level, the proficiency bonus, saves, skills, features and pending choices.
- Acceptance: a character with a pending slot shows it in `build`.

**A78 Agents propose subclasses and feats.** As a club admin's agent, I want to create and update subclasses and feats, so I can draft content. *(agent_access)*
- Only a club admin connection can. A game master's connection is refused.
- A row is retired with `is_active`. There is no delete.
- Acceptance: a game master's connection is refused with a clear message.

**A79 Agents propose features.** As a club admin's agent, I want to create and update features, so I can draft content. *(agent_access)*
- The same rules as A78 hold, and the same limits as U333.
- Acceptance: a feature at level 21 is refused.

### How the rules meet existing behaviour

| Rule | Existing behaviour | Decision |
| --- | --- | --- |
| Passive perception | A manual field on the sheet | It stays manual |
| Ability scores | Entered by hand | They stay manual. Picks never change them |
| Sheet panels | Follow `can_view` | The new panels follow it |
| Dead and archived | `life.can_act` blocks actions | Picks are blocked the same way (U146) |
| Option admin | `option_admin_required` guard | Reused. Others get a 404 |
| Delete blockers | Used rows block delete | A row with a pick is archived |
| SRD credit | Shown with spell scrolls (U313) | The same text is reused |
| MCP content | Club admin only (A70) | The same here |
| Club feature switches | `accounts.features` | No new switch |

### What this changes
- `docs/USER_STORIES.md`: adds Round 56, stories U324 to U335 and A76 to A79.

### Out of scope
- Multiclassing (a separate epic).
- Spells and spell slots.
- AC, HP, attacks and damage.
- Ability score changes from picks.
- Choices inside a feat.
- Picks and proficiency marks over MCP.
- Bundles for the new kinds.
- A feature toggle.
- Text that is not from the SRD.

### Decisions made without the owner
1. **New ids.** The epic spec used Round 55, U323-U334 and A73-A76. Main already uses U323, A73-A75 and Round 55 (terrain). This round uses Round 56, U324-U335 and A76-A79 in the spec's order.
2. **Who may mark a proficiency (U325).** The spec does not say. The sheet slice decides.
3. **Seed matching.** The seed matches by name and never creates a species, class or background.
4. **Seed data.** Summaries come from the SRD 5.2.1 PDF.
5. **Subclass level.** The SRD uses level 3. A club sets its own.
6. **Notice.** It shows on screen only.
7. **No toggle.** An empty panel hides itself.
8. **Agents.** They never delete, and never pick or mark.
9. **Limits.** The limits in rule 23 apply to every form and tool.

