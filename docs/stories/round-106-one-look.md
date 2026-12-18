## Round 106: one look (2026-12-18)

**U639 Every create and edit page has a "Back to" link.** As a player or game master, I want a "← Back to <parent>" link above the title of each create, edit, confirm and sub-list page, so that I can always go up one step. *(design)*
- The link comes from `back_url` and `back_label` on the page header.
- A create or edit page links to its list. A confirm, delete or sub-list page links to its object.
- A page in the side menu has no back link.

**U640 One date format on every page and email.** As a player, I want every date written the same way, so that I do not have to read each page anew. *(design)*
- A date reads "18 Dec 2026". A date and time reads "18 Dec 2026, 09:05".
- Only session headings, month headings and one-year lists use the allowed extra formats.
- ISO dates stay only in date inputs, URLs and `datetime=` attributes.

**U641 One status pill on every page.** As a player, I want every status to look like the same pill, so that I can spot it at once. *(design)*
- Every status uses `components/status_badge.html` with a capitalised text.
- A rotation that is open shows the live pill with the text "Open" or "Always open".
- A raw `badge` class becomes the badge component with a tone.

**U642 One mark for an empty value.** As a player, I want the same mark wherever a value is empty, so that a blank never looks like a bug. *(design)*
- A template shows "—" through `{{ value|or_dash }}`.
- Python code uses `core.ui.EMPTY_MARK`.
- `0` and `False` are values, so they stay.

**U643 Header buttons sit in one place.** As a player or game master, I want the page actions in the same place on every page, so that I find them without hunting. *(design)*
- From 576 px the actions sit right of the title on one row.
- Below 576 px the actions sit on their own row under the title.
- A "New" action uses the plus icon. A secondary action goes into the header.

**U644 One print button on every print page.** As a player or game master, I want the same Print button on every print page, so that I can print at once. *(design)*
- Each print page has one primary button with the printer icon and the text "Print".
- The button sits in a toolbar at the top or in the header actions.
- The map print page has one too.

**U645 Review is the main button in the Give coins sheet.** As a game master, I want Review to be the one main button when I give coins, so that I know the next step. *(design)*
- "Review" is the one primary button and sits last.
- "Add another item" and "Add another coin" are outline buttons.
- "Review Batch" is an outline button in the sheet and on the page.

**U646 Every empty list shows the dashed panel and the next step.** As a player or game master, I want an empty list to say what to do next, so that I am not left with a blank table. *(design)*
- An empty page list shows the empty state. A card or side panel shows the compact one.
- An empty table shows the dashed panel in its body, not a bare header.
- The line says what happens next. An action shows only to someone who can take it.

**U647 One spelling and one sign-in word.** As a player, I want the same words on every page, so that the site reads as one product. *(design)*
- The site says "colour", "Sign in", "Sign out" and "GM notes".
- Game text and code names do not change.

**U648 A hint explains the two rarity scales.** As a game master, I want the rarity field to explain its scale, so that I pick the right one. *(design)*
- The item rarity help says everyday goods use Trivial to Exotic and magic items use Common to Legendary.
- The enchantment rarity help says enchantments use the magic item scale.

**U649 Checkbox help text sits under its label on a phone.** As a player on a phone, I want a checkbox, its label and its help in a tidy block, so that I can read and tap it. *(design)*
- Below 576 px the box is in column 1 and the label in column 2.
- The help text and errors sit under the label in column 2.
- The tap target stays at least 44 px.

**U650 The screenshot tool passes two-factor for site admin pages.** As a developer, I want the screenshot tool to pass the two-factor gate, so that I can capture site admin pages. *(design)*
- A role that meets the gate passes setup or verify with the flow helpers.
- A capture that lands on a two-factor page by mistake prints FAIL.

**U651 Checks keep every page on the shared look.** As a developer, I want tests that fail when a page drifts, so that the look stays the same. *(design)*
- A test fails on a raw date format, a raw badge class or a hand-written print button.
- A test fails on a header-only table or a wrong word.
