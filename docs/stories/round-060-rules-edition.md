## Round 60: rules edition (2026-12-15)

**U366 New clubs get 2024 starting kits, with 2014 kept inactive.** As a club admin, I want the default starting equipment to follow the 2024 rules and the old kits kept off, so new characters get the current kits. *(starting_equipment)*
- A new club gets an active "2024 D&D Default" template with SRD 5.2.1 kits.
- The old kits sit in an inactive "2014 D&D Default" template.

**U367 Class kits use Option A.** As a player, I want my class to give its fixed Option A kit, so I do not pick weapons and armour one by one. *(starting_equipment)*
- Each class kit lists its items and its gold.
- The kit data records the Option B gold for a later story.

**U368 Background kits use Option A.** As a player, I want my background to give its fixed Option A kit, so my starting gear matches the book. *(starting_equipment)*
- Backgrounds in SRD 5.2.1 have a kit. Others have none.

**U369 Club rules edition.** As a club admin, I want to pick the club's rules edition, so new characters follow the 2024 or the 2014 rules. *(accounts)*
- The club settings page has a "Rules edition" choice. It defaults to 2024.
- A short note says that existing characters keep their edition.

**U370 Edition in the option admin.** As a club admin, I want to see and set the edition of an option, so the right options show for each edition. *(character_options)*
- Subclass, feat, feature and option forms show the edition.
- The same name can exist once per edition.

**U371 A character keeps its edition.** As a player, I want my character to keep the edition it was made under, so a club switch never changes it. *(player_characters)*
- A new character takes the club's edition.
- Its features, subclasses and feats follow its own edition.

**U372 The 2014 option set is seeded and used only under 2014 rules.** As a club admin, I want the 2014 options to exist but stay off for 2024 characters, so I can switch back without adding data. *(character_options)*
- The seed adds 2014 rows tagged "2014" when that edition is allowed.
- Rows tagged for both editions are never duplicated.

