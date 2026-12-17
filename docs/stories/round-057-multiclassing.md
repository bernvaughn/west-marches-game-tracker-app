## Round 57: multiclassing (2026-12-15)

This round adds user stories for multiclassing. It is docs only: it changes no code, no templates, and no migrations. A character splits its levels between classes, for example "Fighter 3 / Wizard 2". It builds on level (U50), level up (U115), Round 56 (U324-U335, A76-A79), the club switches (U225-U236), death and archive (U138-U147), stats (U179, U180) and starting gear (U97, U103).

### Rules every story shares
1. **Storage.** The first class stays on the character. Added classes are stored apart. The first class level is the total level minus the added levels.
2. **No data migration.** Existing characters are single class characters.
3. **Added classes.** Only listed club classes can be added. A custom (typed) class can only be the first class. An added class never repeats the first class.
4. **Need a first class.** A character with no class, or with a blank level, cannot add a class.
5. **Prerequisites are not checked.** The level up form says: "Multiclassing usually needs 13 in the main ability of both classes. The app does not check this."
6. **Level up.** One class select shows for each gained level. It defaults to the first class. It shows only when there is a choice. With no choice the form stays the same as today. The owner levels up.
7. **Switch.** A tenth club switch, "Multiclassing", is on by default. When it is off, level up and the Classes page offer no new class. Characters keep their added classes and can still level them.
8. **Classes page.** It shows each class and its level. You can set levels (0 removes an added class), add a class, and add a note of up to 200 characters. The total level becomes the sum, 1 to 20. The owner, game masters and club admins can use it (`can_edit_character`). The owner of a dead or archived character cannot (`life.can_act`). Staff can.
9. **Edit form guard.** With added classes, the level field reads "Total level". A save fails with a plain message that points to the Classes page when it leaves the first class below 1, clears the level, clears the first class, or sets the first class to an added class.
10. **History.** Every level up, Classes page save and edit form change of level or first class writes one row. Rows list newest first with who and when. The coin ledger is not touched.
11. **Class level and total level.** Class and subclass features use the class level. Species and background features and the proficiency bonus use the total level.
12. **Class role.** A class feature has the role any, first or added. SRD "Core <Class> Traits" are first. Each SRD class gets a "Multiclass <Class> Traits" feature (added, level 1). Bard, Ranger and Rogue get a one-skill choice there.
13. **Existing clubs.** `seed_srd_features --all --apply` adds the Multiclass Traits and marks Core Traits as first. It changes a role only from any to first on SRD Core Traits.
14. **One subclass per class.** Each is picked through that class's subclass feature at that class level.
15. **Inactive picks stay.** Removing an added class hides its picks and keeps them.
16. **Starting gear.** It comes from the first class at the total level. An added class gives none.
17. **Display.** A single class character shows what it shows today. A multiclass character shows "Fighter 3 / Wizard 2": the first class, then added classes in the order added.
18. **Stats.** The class card counts a character under each of its classes. Species and class pairs use the first class. The level card uses the total level.
19. **Agents.** Agents read classes. They set a feature's class role on a club admin connection only. No tool changes class levels.
20. **Archived class.** An added class on an archived club class still counts. Level up offers it only to characters that already have it.
21. **Not a rules engine.** The app does not work out hit points, spell slots, multiclass spellcasting or prerequisites.

### Stories

**U349 Level up into a class.** As a player, I want to pick which class gains a level, so my character can multiclass. *(player_characters)*
- The select defaults to the first class and shows only when there is a choice.
- The form shows the prerequisite line from rule 5.
- Acceptance: a level 4 Fighter levels up into Wizard and shows "Fighter 4 / Wizard 1". With no choice the form is unchanged.

**U350 Correct class levels on the Classes page.** As a game master, I want to set each class level on one page, so I can fix a wrong split. *(player_characters)*
- Setting a level to 0 removes an added class. A note of up to 200 characters can go with the change.
- Acceptance: a game master moves a level from Wizard to Fighter. The owner of a dead character is refused.

**U351 See the level history.** As a player, I want a history of level changes, so I can see who changed what and when. *(player_characters)*
- Level up, the Classes page and the edit form each write one row.
- Acceptance: the move in U350 shows in the history with who and when, newest first.

**U352 Edit the total level safely.** As a player, I want the edit form to keep my class levels whole, so a save does not break the split. *(player_characters)*
- With added classes the field reads "Total level".
- Acceptance: a save that leaves the first class below 1 fails with a message that points to the Classes page.

**U353 Features, choices and subclasses follow each class level.** As a player, I want each class to show its own features, so the sheet matches my split. *(character_build)*
- Each class and subclass uses its class level. The proficiency bonus uses the total level.
- Acceptance: a Fighter 3 / Wizard 3 picks a subclass for each class, and each shows features up to its class level.

**U354 First class and multiclass traits.** As a player, I want the first class to give its saving throws and full level 1 traits, and an added class to give only its multiclass traits, so I follow the SRD. *(character_options, character_build)*
- A feature has the class role any, first or added.
- Acceptance: a Fighter who adds Wizard gets Wizard multiclass traits and no Wizard saving throws.

**U355 SRD multiclass traits for new and existing clubs.** As a club admin, I want the SRD multiclass traits seeded, so my club has them. *(character_options)*
- New clubs get them on creation. Existing clubs get them from the seed command.
- Acceptance: `seed_srd_features --all --apply` run twice adds nothing the second time. Bard, Ranger and Rogue get a one-skill choice.

**U356 A club turns multiclassing off.** As a club admin, I want a switch for multiclassing, so my club can keep single class characters. *(accounts, player_characters)*
- Off means no new class on level up or the Classes page.
- Acceptance: with the switch off, level up offers no new class. A Fighter 3 / Wizard 2 keeps both and can level either.

**U357 Existing characters keep their class.** As a player, I want my current character to stay as it is, so nothing is lost. *(player_characters)*
- Acceptance: an existing level 5 Fighter shows "Fighter" and level 5, as before.

**U358 Every page shows all classes.** As a player, I want every page to show all my classes, so the split is clear everywhere. *(player_characters, accounts, play_sessions, downtime, newsletter)*
- This covers the lists, dashboard, selector, print pack, attendance, downtime award, newsletter and stats.
- Acceptance: each shows "Fighter 3 / Wizard 2". Stats count the character under each class. Single class pages look the same.

**U359 Starting gear comes from the first class.** As a player, I want starting gear from my first class, so gear stays simple. *(character_build, starting_equipment)*
- Acceptance: a Fighter 4 / Wizard 1 gets Fighter gear for level 5 and no Wizard gear.

**U360 New pages work at 390 and 1280, by keyboard and in print.** As a player on a phone or a keyboard, I want the new pages to work, so I can use them anywhere. *(player_characters)*
- Acceptance: the Classes page at 390 wide has no sideways scroll. Every control works by keyboard.

**A80 Agents read a character's classes.** As an agent, I want classes in the character tools, so I can see the split. *(agent_access)*
- Acceptance: `get_character` returns `classes` and `class_summary`. `list_characters` returns `level` and `class_summary`.

**A81 Agents set a feature's class role.** As a club admin's agent, I want to set `class_role` on a feature, so I can draft class traits. *(agent_access)*
- Only a club admin connection can. A game master's connection is refused.
- Acceptance: `class_role` on a species feature is refused.

### How the rules meet existing behaviour

| Rule | Existing behaviour | Decision |
| --- | --- | --- |
| Level up | The owner levels up (U115) | Same. The owner also picks the class |
| Edit form level (U50) | A plain level field | It reads "Total level" with added classes and is guarded |
| Club switches (U225-U236) | Nine switches. Off keeps data (U234) | A tenth switch. Off keeps added classes |
| Dead and archived | `life.can_act` blocks actions (U146) | The same on the Classes page |
| Features follow level | Round 56 rule 9 | Per class level. Species and background use total level |
| Saving throws | From the class (U324) | From the first class only |
| Subclass pick | Through a feature (U329) | One per class |
| Inactive picks | Hidden and kept (U330) | The same for a removed class |
| SRD seed | `seed_srd_features` (U334) | Adds multiclass traits, marks Core Traits |
| Feature admin | U333, A79 | Adds the class role |
| Starting gear | First class (U97, U103) | Unchanged |
| Stats | Class card and level card (U179, U180) | Each class counts. Level card uses total |
| MCP build block | A77 | Unchanged. Classes are added beside it |
| Status change history | Append-only | Level history is append-only too |
| Coin ledger | Coin changes only | Not touched |

### What this changes
- `docs/USER_STORIES.md`: adds Round 57, stories U349 to U360 and A80 to A81.

### Out of scope
- Hit points, spell slots and multiclass spellcasting.
- Prerequisite checks.
- Multiclass at creation. Add a class on the Classes page after creation.
- MCP tools that change levels.
- Bundles.

### Decisions made without the owner
1. **New ids.** The epic spec left the ids open. U348 is held by an open branch, so this round uses U349-U360 and A80-A81 in the spec's order.
2. **Round number.** Main has no Round 57 now, so this is Round 57.
3. **Titles.** The "(A series)" note in the spec is not part of the A80 and A81 titles.
4. **Placement.** The round sits after the last round in the file.

