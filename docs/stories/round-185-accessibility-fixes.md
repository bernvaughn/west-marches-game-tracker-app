## Round 185: accessibility fixes (2026-12-23)

The 2026-12-22 accessibility review found gaps for keyboard, screen reader, phone and low vision users. These stories close them.

**U884 Town filter chips say which one is selected.** As a screen reader user, I want the Town filter chips to say which one is selected in a valid way, so that I know which shops I see. *(shops)*
- The selected chip has `aria-current="true"`.
- No chip has `aria-checked`.
- The chips still work as links with JavaScript off.
- Axe `aria-allowed-attr` passes on the Town page.

**U885 Locked milestones on the dashboard are readable.** As a player with low vision, I want locked milestone labels to be readable, so that I can see what I can earn next. *(play_sessions)*
- The label and badge reach 4.5:1 in light and dark.
- Locked differs from earned by more than colour (dashed border).
- The RSVP buttons reach 4.5:1.

**U886 The shop table has big enough info links and named columns.** As a player on a phone or with a screen reader, I want the shop table info links big enough to tap and the columns named, so that I can read and use the table. *(shops)*
- Each info link has a 24 by 24 target.
- Headers have `scope="col"`.
- The table has a name.

**U887 Checkboxes, radios and switches are big enough to tap.** As a player on a phone, I want checkboxes, radios and switches at least 24 by 24, so that I tap the one I mean. *(core)*
- Checkboxes, radios and the `#shop-open` switch are 24 by 24.
- The Ledger "History" links are 24 high.
- Axe `target-size` passes on Items, Ledger, Choices and Bulk award.

**U888 Inventory tags need no sideways scroll.** As a keyboard user, I want the inventory tags to wrap, so that I can reach every tag without a sideways scroll. *(player_characters)*
- Tags wrap at every width.
- There is no sideways scroll.
- The note pill is 24 high.
- Axe `scrollable-region-focusable` passes.

**U889 Sheet headings and sections are in order.** As a screen reader user, I want the sheet headings to go down one step and each section to have its own name, so that I can move around the sheet. *(player_characters)*
- No `heading-order` failure on any tab.
- No `landmark-unique` failure.
- The look and the printed sheet do not change.

**U890 The downtime result pop-up keeps focus.** As a keyboard user, I want focus to stay in the downtime result pop-up, so that Escape closes it and I return to my job. *(downtime)*
- Focus is in the pop-up after the result shows.
- Escape closes it.
- Focus returns to the job's button.
- The sound button has `aria-pressed` and the name "Sound".

**U891 Every pop-up has a name.** As a screen reader user, I want each pop-up to have a name, so that I know what opened. *(core)*
- `#app-modal` gets `aria-labelledby` that points at the loaded title.
- The attribute goes away on close.
- A test fails when a pop-up has no title.

**U892 A failed form moves focus to the first error.** As a keyboard or screen reader user, I want focus on the first error after a failed submit, so that I can fix it at once. *(accounts)*
- A form with an error summary focuses the summary.
- A form with no summary focuses the first field with `aria-invalid="true"`.
- Each field with an error is marked.
- The display name has `autocomplete="nickname"`.

**U893 An axe check keeps the accessibility fixes in place.** As a builder, I want an axe-core check in the browser tests, so that a later change cannot bring the gaps back without a red test. *(tests)*
- Axe-core 4.10.2 is vendored and loads from no network.
- `tests/axe.py` runs named rules without a CSP violation.
- A sweep checks each named rule on each named page at 390px and 1280px, light and dark.
