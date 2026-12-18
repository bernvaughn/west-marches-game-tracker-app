## Round 97: club data (2026-12-18)

A club admin takes the club's data out, edits many items at once and sees how coins flow. CSV files, a full club export, an item grid and an item import all stay club scoped. Players see none of it. Nothing here writes ledger rows or moves coins or items between characters.

**U590 Exported text never runs as a spreadsheet formula.** As a club admin, I want exported text that starts with a formula character to stay plain text, so that opening a file in a spreadsheet never runs a formula. *(core, play_sessions)*
- A cell that starts with `=`, `+`, `-`, `@`, tab or return gets a leading `'`.
- The attendance report uses the same guard.
- An import removes the `'` again, so an exported file imports back unchanged.

**U591 Download the item catalogue as CSV.** As a club admin, I want to download the item list as a CSV file, so that I can keep or analyse it in a spreadsheet. *(items)*
- The file holds the filtered item list, every page, with the columns of the design.
- Retired items come only when "Show retired" is on.
- Only club admins can download it.

**U592 Download the ledger as CSV.** As a club admin, I want to download the ledger as a CSV file, so that I can audit the club's coins. *(ledger)*
- The file has one row per ledger line.
- It follows the filters of the ledger page.
- Only club admins can download it.

**U593 Download the character list as CSV.** As a club admin, I want to download all characters as a CSV file, so that I can see the whole club in a spreadsheet. *(player_characters)*
- The file lists every character of the club with player, status, level, classes, species, XP and coins.
- Only club admins can download it.

**U594 Keep a full copy of my club.** As the club owner, I want to ask for a full export on Club settings and download it when it is ready, so that I own a copy of my data. *(accounts, core)*
- The owner and site admins can ask for an export. One export waits or runs per club at a time.
- The page shows the state of the export.
- A ready export downloads as a ZIP of JSON files.

**U595 A club export leaves out secrets and other clubs.** As the club owner, I want the export to hold no secrets and no data of other clubs, so that sharing the file is safe. *(core)*
- No password, email or token is in the file.
- People appear by display name only.
- No row of another club is in the file.

**U596 A club export link expires after 7 days.** As the club owner, I want old export files to go away, so that old copies of my data do not stay in the database. *(core, accounts)*
- A ready file can be downloaded for 7 days.
- After that the job deletes the content and the page says "Expired".

**U597 Edit many items in a grid.** As a club admin, I want to change price, weight, tags and rarity of many items in one grid, so that I do not edit items one at a time. *(items)*
- The grid shows one page of 50 rows, with the search, tag and magic type filters of the item list.
- One Save stores all changes.
- Generated items are read only and show "takes its values from the base item".

**U598 A grid save is all or nothing, with errors on the cell.** As a club admin, I want a grid save to store every row or none, so that a mistake never leaves half the changes. *(items)*
- An error shows on the cell and nothing is saved.
- The page keeps what the user typed.
- Only active tags of the club are accepted. The grid never creates tags.

**U599 The grid warns when someone else changed an item.** As a club admin, I want a warning when another admin changed an item, so that I do not overwrite their work by mistake. *(items)*
- A changed row shows the saved values and "Someone else changed this item since you opened the page."
- A second Save overwrites.
- Unchanged rows never warn.

**U600 Preview an item CSV import before saving.** As a club admin, I want to see what an item CSV import will do before it saves, so that I can fix mistakes first. *(items)*
- The preview lists adds, changes with old and new values, skips and errors.
- Rows match by id, else by name ignoring case. Two items with one name is an error that asks for the id.
- The file is at most 1 MB and 2,000 rows.
- Nothing is saved until the admin confirms.

**U601 An item import respects the plan's item limit.** As a club admin, I want an import to stop at the plan's item limit, so that the club never goes over its plan. *(items, accounts)*
- New rows must fit the item limit of the plan.
- If they do not fit, the preview shows the plan message and has no Save button.

**U602 See coins that enter and leave the club each week.** As a game master, I want to see the coins that enter and leave the club each week by source, so that I can tell if the campaign gives too many or too few coins. *(ledger)*
- The page shows ISO weeks, Monday start, for 4, 12, 26 or 52 weeks. The default is 12.
- Reversals count in the source they reverse.
- Game masters and club admins see the page. Players do not.

**U603 See average wealth by level over time.** As a game master, I want to see average wealth by level over time, so that I can see how the economy changes as characters grow. *(ledger, player_characters)*
- Wealth is coins plus held items at today's values.
- The page shows up to 6 evenly spaced weekly snapshots in the range.
- A cell with fewer than 2 characters shows "—".
