## Round 108: game master speed (2026-12-18)

A game master or club admin needed too many screens for routine club work. These stories shorten the after-session checklist, the wrap-up, three long forms, invites, club settings, the rosters and the items list.

**U646 Long admin pages share one tab bar, save bar and sortable header.** As a game master or club admin, I want long admin pages to look and work the same way, so that I find the tabs, the Save button and the sort links where I expect them. *(core)*
- A tab bar is a row of links with a count badge and `aria-current="page"` on the active one. It wraps at 390 px.
- A save bar sticks to the bottom of a form, above the phone bottom bar, with one primary Save and a Cancel link.
- A sortable header reads `?sort=` and `?dir=`, keeps `q` and the filters, sorts blank values last and sets `aria-sort`.
- A checkbox list can show as wrapping chips that are 44 px high on a phone.

**U647 The after-session checklist counts what it shows, with one Wrap up button.** As a game master, I want the checklist count to match its rows, so that I know what is left after a session. *(play_sessions)*
- The count covers attendance, recap, loot, downtime points and newsletter, and only the rows that show.
- Each row shows "Done" or "Not done".
- Map and Character slips sit under a "Tools" heading and are not counted.
- The game master home and the session page each have one "Wrap up this session" button, and "See wrap-up" once a wrap-up is active.

**U648 The wrap-up shows who played and what the save gives.** As a game master, I want the wrap-up to show who played and what Save will give, so that I do not give rewards by mistake. *(play_sessions)*
- A "Who played (n)" line of character chips sits at the top of the form.
- With no attendance, the form is disabled and one "Take attendance" button shows. The view refuses a POST with no rows.
- A summary above Save gives the XP, downtime points, coins or items and map credit, and leaves out parts that are zero.

**U649 A downtime action edits as a compact reward table.** As a game master, I want a downtime action form that fits on a screen, so that I can edit its rewards without long scrolling. *(downtime)*
- Each entry is a row that opens one at a time and shows its label, weight and reward.
- Rows with errors and new rows are open.
- "Add entry" and "Add item" add a row, and "Remove" hides it.
- Save sits in the save bar.

**U650 The shop edit page puts Stock first and shows only used departments.** As a game master, I want the shop edit page to start with the stock, so that I do not scroll past settings I rarely change. *(shops)*
- Anchor tabs run in this order: Stock, Buy list, Enchantments, Shopkeeper lines, Shop details.
- The details form is last and uses the save bar.
- Only departments in use show, with an "Add department" button. Without JS, one blank select shows. The cap stays 12.

**U651 Invites live on one page with tabs.** As a club admin, I want one Invites page, so that I do not hunt for invite tools in three places. *(accounts)*
- The page is titled "Invites" with the tabs "Add by email", "Links" and "Waiting (n)".
- The old URLs still work.
- Admins see one "Invites" menu entry. The Links tab hides when invite links are off.

**U652 Each invited email shows a date and a status, with Resend and Remove.** As a club admin, I want to see who I invited and what happened, so that I can send again or take back an invite. *(accounts)*
- One table lists Email, Invited (date), Status and actions.
- Status is Invited, Joined, Expired or Declined. Withdrawn offers are hidden.
- Resend and Remove show only for Invited and Expired rows. Remove asks first.
- "Waiting" lists only people who asked to join.

**U653 Item tags are picked as chips.** As a game master, I want to pick item tags as chips, so that I see all choices at once. *(items)*
- The tags field uses the chip style, in alphabetical order.
- A "Filter tags" box shows when the club has more than 12 tags.

**U654 The item form shows one suggested value, weight in lb and an Advanced part.** As a game master, I want a shorter item form, so that I can add an item quickly. *(items)*
- The help text shows only the band for the chosen rarity, or "Pick a rarity to see a suggested value."
- Weight is "Weight (lb)" with two decimals, and a blank means no weight.
- Stacking and leftovers sit in an "Advanced: stacking and leftovers" part that opens when one of its fields has a value or an error.

**U655 Club settings save with one button and link to the other settings.** As a club admin, I want one Save for club settings, so that I do not lose changes. *(accounts)*
- Features, timezone, rules edition, starting level, weight and pets save with one button in the save bar.
- Turning a feature off shows a confirm before anything is saved.
- The contact email keeps its own "Save email" form.
- An "Other settings" card links to session settings and shop settings.

**U656 The Characters list shows coins, points and last session, with search and sort.** As a game master, I want to see and sort characters by what matters, so that I find the ones that need care. *(player_characters)*
- Columns are Name, Level, Class, Owner, Coins, Downtime points (when downtime is on) and Last played (date or "Never").
- Search matches name and owner. Sort works on name, level, coins, points and last played.

**U657 The People list shows last session, with search and sort, and New ends after 30 days.** As a club admin, I want to see when each person last played, so that I can spot people who drifted away. *(accounts)*
- A Last played column shows the latest played session of any of their characters.
- Search matches name and email. Sort works on name, joined and last played.
- "New" shows for 30 days after joining and only until the member plays.
- The header link "Invited people" reads "Invites".

**U658 The attendance report has From and To labels and lists every character.** As a game master, I want the attendance report to show every character, so that I see who never played. *(play_sessions)*
- "From" and "To" are visible labels.
- Every character that is not retired has a row, with zeros when it never played. The CSV matches.

**U659 The items list has clear filter names and bulk remove tag and retire.** As a club admin, I want clear filters and bulk actions on the items list, so that I can tidy many items at once. *(items)*
- The disclosure reads "Search and filter", the submit "Apply" and the reset link "Reset". "Clear" becomes "Select none".
- An empty table offers "Reset filters".
- The bulk bar has "Add tag", "Remove tag" and "Retire". Retire asks first. The limit is 500 items.
