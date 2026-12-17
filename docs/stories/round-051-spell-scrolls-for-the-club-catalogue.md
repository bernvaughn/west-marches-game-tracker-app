## Round 51: spell scrolls for the club catalogue (2026-12-12)

**U313 Add spell scrolls to the catalogue.** As a club admin, I want to add spell scrolls to my club's item catalogue, one ordinary item per spell, tagged by spell level and school, so I can offer scrolls without typing each one in by hand. *(items)*
- The import is opt-in: a club admin runs "Add spell scrolls"; nothing changes for clubs that do not.
- The admin picks spell levels (cantrips to level 3 preselected) and sees an editable price per level before importing.
- Each scroll is named "Spell Scroll: <spell>", priced and rated by level (SRD 5.2.1 scroll costs, doubled), is a scroll magic item, is "Not allowed as starting equipment", and is described by level and school only.
- Re-running adds only the missing scrolls and never overwrites an edited item; added and skipped scrolls are reported.
- Every scroll is tagged "spell scroll", its spell level and its school, reusing existing tags by lower-case name.
- Only the admin's club is changed. The SRD 5.2.1 CC-BY-4.0 attribution is shown on the import page.
- The import page works on a phone.
- GET never writes; the admin guard covers GET and POST.

**U314 A note pill on the character sheet.** As a player, I want to see my note on each item in my inventory, so I don't have to open every one to remember what it says. *(player_characters)*
- A row with a note shows a note pill under the item name, with the start of the note on one line (about 40 characters) and "…" if it is cut off.
- Clicking the pill opens a pop-up with the full note, keeping line breaks. For the owner it is the existing edit form; for a game master or club admin who is not the owner it is read-only. The pill replaces the filled note icon and the inline note text under the name. A row without a note keeps the "Add note" button.
- The printed sheet shows the full note; the pill is hidden on paper.
- It works on a phone screen and does not widen the table; no new column is added. Without JavaScript the pill links to a plain page.
- Who can see and change notes, and the 1,000-character limit, do not change. The app never runs HTML in a note.

**U315 A banner when magic starting items are left.** As a player, I want a clear banner when my character still needs magic starting items, so I do not miss it. *(player_characters, starting_equipment)*
- A banner near the top of the character sheet says "You have magic starting items to choose", with a "Choose magic items" button to the magic step. It replaces the small icon button in the toolbar.
- It shows while at least one slot is left to fill, including before the step is opened and after a request is declined.
- It hides once every slot is picked or waiting on an admin, or starting items are marked done.
- The owner, club admins and game masters see it.
- If the inventory lock notice also applies, one combined notice shows, not two. It fits at 390 and 1280 wide and does not print.

