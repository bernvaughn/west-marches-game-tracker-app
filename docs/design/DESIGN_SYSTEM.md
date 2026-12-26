# Design system (U35)

Parchment and ink. Warm off-white surfaces, dark ink text, one accent colour, serif headings, a plain sans-serif for data. Light and dark: the app follows the device, and a Theme switch in the site menu (Auto, Light, Dark) overrides it. Dark values live in one `[data-bs-theme="dark"]` block in `tokens.css`; in dark, `--wm-on-accent` is dark ink, accents and `*-deep` colours are light, and `*-soft` colours are dark tints. Print is always light. One primary action per page.

## Files and load order

`base.html` loads, in this order: Journal, `tokens.css`, `components.css`, `app.css`, `coins.css`, `areas/accounts.css`, `areas/characters.css`, `areas/setup.css`, `areas/catalogue.css`, `areas/agent.css`, then `print.css`.

- `tokens.css`: every `--wm-*` token, the `@font-face` rules and the `--bs-*` bridge.
- `components.css`: Bootstrap overrides and one class block per component. Tokens only, no raw hex.
- `areas/*.css`: one file per sweep story. Put area-only rules here, with tokens. Do not edit `components.css` in a sweep.
- Vendored: Bootstrap Icons 1.11.3 sprite and Source Serif 4 (600, 700). Nothing loads from a CDN.

Journal compiles hex values into `.btn-*` and the headings. The `--bs-*` root variables do not reach them, so `components.css` overrides them. Use the `wm-*` classes and tokens; do not fight Journal in a page.

The live reference is `/site/design/` (site admin only).

## Tokens

### Spacing
`--wm-space-1..7` = 4, 8, 12, 16, 24, 32, 48 px. **Do** use these for every gap and padding. **Don't** write raw px values.

### Type
`--wm-font-heading` (Source Serif 4) for headings and the brand. `--wm-font-body` (system sans) for everything else. `--wm-text-xs..3xl` and `--wm-leading-tight/normal`. h1 is clearly larger than h2. **Don't** pick sizes by hand.

### Colour
Roles: `surface`, `surface-raised`, `surface-sunken`, `border`, `text`, `text-muted`, `accent`, `accent-hover`, `on-accent`, `success`, `warning`, `danger`, `info` (each with a `-bg` pale variant) and `neutral-bg`. Every text pair is 4.5:1 or better, and a test enforces it. The accent is Journal's red hue, darkened. **Do** pair danger with an icon or text: it looks close to the accent. **Don't** convey meaning by colour alone.

### Coins
`--wm-coin-cp/sp/gp/pp` (and `pp-bg`) are the text colours, unchanged from U31. `--wm-coin-dot-*` colour a small metal dot before each amount (copper, silver, gold, platinum), so gold reads as gold. Platinum is light text on a dark chip (8:1, and the chip is 8:1 against the page). Print stays black with no dots.

### Shop presets
`--wm-shop-<preset>-deep` and `--wm-shop-<preset>-soft` for parchment, forest, ember, ocean, violet and slate. Deep reads with light text (`--wm-on-accent`), soft reads with dark text (`--wm-text`); a test enforces AA for both. Use them with `banner`.

### Radii
`--wm-radius-sm/md/lg` = 4, 8, 12 px.

### Shadows
`--wm-shadow-1` (cards) and `--wm-shadow-2` (menus, modals). Two levels only.

### Focus ring
`--wm-focus-ring` (a 3 px accent halo) plus `--wm-focus-outline` (a solid 2 px outline, kept for forced-colours mode). Never remove the focus indicator.

### Sizes
`--wm-size-touch` (2.75rem, the phone tap target), `--wm-size-form` (40rem, a form column) and `--wm-size-narrow` (28rem, a narrow card). Use them instead of raw `44px`, `40rem` or `28rem`.

## Components

All live in `templates/components/`. Each file starts with a `{% comment %}` block that lists its context and an example.

**Wrapper pattern.** A part that repeats in a page and wraps content uses an include pair: `card_open.html` and `card_close.html`, `section_open.html` and `section_close.html` (a card footer uses `card_footer.html` and `card_footer_close.html`). A part that wraps a whole HTMX response is a template that the partial extends: `modal_frame.html` has blocks `title`, `subtitle`, `body`, `footer` and an outer `content` block. A form partial wraps `{{ block.super }}` in a `<form>`.

- **approvals_dropdown** (`_approvals_dropdown.html`): the top-bar menu that lists waiting approvals with counts. Do: show it only when something waits. Don't: add rows for items that need no action.
- **confirm_modal** (`_confirm_modal.html`): a modal that extends `modal_frame.html` with a summary, Cancel and one confirm button. Do: state what will change. Don't: use it for a choice that has no side effect.
- **nav_key** (`_nav_key.html`): the menu key that explains the role marks, shown only to a game master or admin. Do: keep one row per role. Don't: show it to a plain player.
- **pager** (`_pager.html`): page links with a "Showing X-Y of Z" count. Do: pass `noun`. Don't: render it for a single page.
- **shop_switcher** (`_shop_switcher.html`): a dropdown to move between open shops. Do: mark the current shop. Don't: show it when no shop is open.
- **form_error_summary** (`form_error_summary.html`): a box that lists every form error with a link to its field. Do: put it above the form. Don't: show it when the form has no errors.
- **password_rules** (`password_rules.html`): the password rules as a checklist with a cross and "Not met" on a failed rule. Do: pass `rules` from `password_rules()`. Don't: rely on color alone.
- **item_picker** (`item_picker.html`): the shared search picker for one or many items. Do: reuse it for every item field. Don't: build a second picker.
- **loot_rows** (`loot_rows.html`): preview rows for loot before it is given out. Do: pass the rows from `loot_preview()`. Don't: format loot by hand.
- **member_status** (`member_status.html`): an inline badge for a new or inactive member. Do: use it next to a name. Don't: add a newline, because it renders inline.
- **next_todo** (`next_todo.html`): the "Next on your list" box with one action for a character. Do: show one item. Don't: list every to-do.
- **request_character_chip** (`request_character_chip.html`): a character chip with an "Archived" badge when needed. Do: use it in request lists. Don't: use it where the character cannot be archived.
- **trait_pills** (`trait_pills.html`): an inline list of coloured trait pills with a "+N more" tail. Do: cap the list. Don't: add a newline, because it renders inline.
- **starter_badge** (`starter_badge.html`): a small "Starter" mark for content a new club was given. Takes no context. Do: let the caller decide who sees it. Don't: show it to players.
- **dismiss_hint** (`dismiss_hint.html`): a Dismiss button that hides one dashboard hint for the member or one character. Context: `key`, `character`, `label` (default "Dismiss"), `target`, `next`. Do: wrap the hint in an element with `data-hint`. Don't: hand-write a dismiss form.
- **page_header**: the one `h1`, subtitle, one primary action, secondary actions, breadcrumbs. Do: one primary action. Don't: add a second `h1`. Layout: from 576 px the title sits left and the actions sit right on one row; below 576 px the actions sit on their own row under the title. A "New X" action uses the `plus-lg` icon. Don't: put a secondary action in a `<p>` under the header.
- **card**: raised surface with header, body, optional footer. Don't nest cards.
- **section**: titled `h2` block with a rule. Use to group a page; don't use for one-off spacing.
- **data_table**: CSS classes, not an include. Markup: `<div class="wm-table-scroll"><table class="table table-sm table-striped wm-data-table">`, numbers in `td.num`, buttons in `td.actions`, and `data_table_empty.html` in `{% empty %}`. Do: wrap in `wm-table-scroll`. Don't: clip columns. Row actions (U84): an actions cell that holds icon buttons in `<div class="wm-row-actions btn-group btn-group-sm">` (or has class `wm-row-actions-cell`) sticks to the right edge of `.wm-table-scroll`, so the row's buttons stay visible at 390 px with no sideways scroll. Give each button `aria-label`, `title` and `data-wm-tooltip` (model: `characters/detail.html`). Sticky is opt-in: a `td.actions` of text buttons scrolls as before, because a wide sticky cell would cover the row. Worded cells are not sticky, and new rows use words. An "Actions" dropdown keeps `data-bs-popper-config='{"strategy":"fixed"}'` so `.wm-table-scroll` does not clip it. `.wm-date` keeps a date cell on one line. `.wm-col-optional` (on th and td) hides a low-value column below 576 px. `.wm-num-wrap` (on a `td.num` and its `th`) lets a coin amount wrap between coins instead of staying on one line. A themed table sets `--wm-table-sticky-bg` so the sticky cell matches its background. On phones, add a phone-only summary cell (`d-sm-none`) as the first column holding the key facts (who, what, status), and mark the other low-value columns `wm-col-optional` so the row stays readable below 576 px without sideways scroll. Exception: the character sheet inventory (`.wm-sheet-inventory`) stacks each row below 576 px, with the actions on their own line under the item name.
- **banner**: `banner_open.html` and `banner_close.html`. A full-width coloured band outside the card, tinted by a shop preset. Do: put it first in the page. Don't: fill a whole card with the preset colour.
- **stat**: label and value. **definition_list**: `(term, value)` pairs.
- **explain**: `{% explain "ac" %}` renders a "?" button and a one-sentence bubble. Sentences live in `core/stat_help.py`. Do: put it beside a stat name. Don't: use it for long text. Enter, Space or a tap opens it; Escape or a press elsewhere closes it.
- **setup_progress** shows the current setup step, a progress meter and a link to the full checklist.
- **setup_actions** shows the submit, skip and finish later controls on a setup form. Use it when the form has one save action.
- **back_link**: the one "back to the parent" link: muted, arrow icon, a gap, a phone touch target. Pass `back_url` and `back_label` to `page_header` to render it above the title. Do: use it for every back link, above the title, with the label "Back to <parent>". Don't: use an outline button or a plain `<a>`.
- **page_header_open / page_header_close**: a page header whose actions are template markup (POST forms, partials, several buttons). Put the markup between the two includes. They sit in `.wm-page-actions`, which hides itself when empty.
- **status_badge**: a badge with the tone chosen from one status vocabulary. warning: pending, open, requested, accepted, full. success: approved, confirmed, completed, handled, live. danger: declined. info: reversed, upcoming. Anything else is neutral. Do: use it for every status. Don't: write an if/elif chain. A pill on a player's own request says who acts next, through `badge` or `status_badge`. Examples: "Pick an item", "Waiting for a club admin to decide", "Waiting for a reply", "Answered". The game master inbox and model choices keep "Open", "Handled", "Closed".
- **Shared layout classes** (in `components.css`; see the "Shared layout classes" section of `/site/design/`): `.wm-toolbar`, `.wm-inline-form`, `.wm-card-grid`, `.wm-fieldset` with `.wm-form-row`, `.wm-check-list` (`--inline`, `--chips`), `.wm-filter-pills`, `.wm-section-bar`, `.wm-code-wrap` and `.wm-dl--grid`. An area stylesheet must not repeat them.
- **tab_nav** renders a row of links for navigation. Pass `tabs` (dicts with `label`, `url`, `active` and optional `count`) and `label`. The links use `aria-current="page"` and wrap at 390 px.
- **tabs** switches panels within a page. Pass `tabs` (dicts with `key`, `label`, `url`, `active` and optional `count`), `label`, a unique `prefix` and optional `param` (defaults to `tab`). Follow `tabs.html` for the panel markup. Use the query parameter to select the active tab on the server.
- **save_bar**: `save_bar_open.html` and `save_bar_close.html` wrap the form's one `btn-primary` Save and a Cancel link. Sticky at the bottom, above the phone bottom bar. Do: use it on a long form. Don't: add a second primary button or a raw colour.
- **choice_progress**: one segment for each choice card, plus "3 of 9". States: done, now, set aside, not reached. Each segment has visually hidden text, and "now" is taller with an outline, so colour is not the only cue. Styles are in `areas/choice_cards.css`, which ends with three marked sections: Wide layout, Motion, Reduced motion.
- **choice_deck_card**: the card for one choice: source tag, name in the heading face, one plain sentence, "Pick 1 of 4", and two card backs behind it. Styles are in `areas/choice_cards.css`.
- **option_card**: a label around a real radio or checkbox (not an `aria-pressed` button). It shows the name in the heading face, one plain sentence, a gold rule label, and optional "Good first pick" and SRD badges. Picked comes from `:checked`: the card lifts and gets the accent border and a round tick. It shows a focus ring and is at least 44 px high. A name never breaks inside a word.
- **option_stack**: a group card with two offset edges, drawn as a `<button aria-expanded>`. It shows the group name and count, such as "Simple, 11 weapons".
- **sort_header**: `core/sorting.py` `sort_from_request(request, fields, default)` reads `?sort=` and `?dir=`; `sort_header.html` draws the `th` with `aria-sort`. Links keep `q` and the filters. Do: sort blank values last. Don't: build the sort links by hand.
- **`.wm-check-list--chips`**: a `CheckboxSelectMultiple` as wrapping pills, 44 px high on a phone. Set `attrs={"class": "wm-check-list--chips"}` only. Do: keep the checkbox as the input. Don't: add `wm-check-list` to the same widget.
- **level_badge**: a round badge with a level number; `level` is required, `label` is read aloud. Do: use it at the start of a row. Don't: use it for a count of things.
- **uses_pips**: one dot per use, up to 10, with hidden text such as "3 uses" and the recharge words. Above 10 or with no number it shows `text` as a badge. Wraps `.wm-pips`. Don't: use it on the play copy.
- **filter_chips**: a row of toggle chips that hide list items in the page; `chips` (key and label), `label` and `target` are required. Do: pass only chips that match something. Don't: use it to navigate to another page.
- **badge**: status pill; `text` is required. Don't: a coloured dot without a word.
- **coins**: wraps the `coins` filter in `.wm-coins`. Don't recolour it. The coin *input* widget (`CoinsField`, `.wm-coin-input`) shows four cells in a row, a 2 x 2 grid below 576 px, and four plain labels with a dot. Platinum has no dark pill on input labels (`--wm-coin-pp-text`); the display pill is unchanged.
- **character_chip**: name with an initial avatar; optional link.
- **empty_state**: icon, one line, one action. Use instead of a blank list. `compact=True` gives a smaller panel for a card, dashboard or side panel. `action_class="btn-outline-primary"` fits a page that already has a primary button. Do: one line that says what happens next. Don't: show a header-only table. `data_table_empty.html` shows the same compact panel inside a table body.
- **print_button**: the one Print button (`btn btn-primary wm-print-btn`, printer icon). Context: `label` (default "Print"), `submit` (true for a form submit button, with no `data-wm-print`). Do: one per print page, in a `.wm-toolbar no-print` or the header actions. Don't: hand-write a print button.
- **Empty value**: `{% load ui %}{{ v|or_dash }}` shows "—" for `None`, `""` and an empty list or queryset; `0` and `False` stay. Python uses `core.ui.EMPTY_MARK`. Do: "—". Don't: "-", "n/a" or `default:"-"`.
- **alert**: level (success, info, warning, danger), icon per level. Flash messages (`components/messages.html`) render once, below the page header (`flash_slot` and `flash_messages` tags in `accounts_tags`), or at the top of `main` when the page has no header. They never show in a modal or htmx partial.
- **Dates**: one format, `13 Nov 2026` (`j M Y`), set in `config/formats/en/formats.py` (`FORMAT_MODULE_PATH`). Write `{{ d|date }}`, or `{{ dt|date:"DATETIME_FORMAT" }}` (`13 Nov 2026, 09:05`). Never write an inline format string. HTML date inputs keep ISO.
- **icon**: `{% include "components/icon.html" with name="plus-lg" label="Add" %}`. Icons support labels, never replace them (use a label only for icon-only buttons, via visually-hidden text).
- **reward_card**: one reward in a reveal grid: icon, name, "x3" quantity and a tier (`plain`, `glow`, `big`, from `item.rarity|reward_tier`). Pass `coins_cp` for the coins card. Do: put cards in `<ul class="wm-reward-grid">` inside `[data-wm-reveal]` in `[data-fanfare]`. Don't: mark the tier by colour alone; the name always shows. Reduced motion shows every card at once, with a static tier border.
- **form_layout**: the whole form with a primary Save and a secondary Cancel. Fields render through `templates/forms/` (required mark, help, errors with an icon, no stray colon in labels). Short inputs (number, date) stop at 12 rem; forms stop at 40 rem.
- **modal_frame**: header, body, footer for `#app-modal`. Below `sm` the modal is full screen, except a sheet (`wm-modal-sheet`), which sits at the bottom and is as tall as its content, up to 90 dvh. Only the buy sheets opt in.
- **qty_stepper**: minus button, number input, plus button, each at least 44 px. Pass `hx_get` to refresh a summary. Do: use it for a whole-number quantity the player sets. Don't: use it for a free number such as coins or XP; use a plain input.
- **toast_container**: bottom-right toast notifications (bottom-center on mobile). Trigger via `HX-Trigger: {"toast": {"message": "...", "type": "success|warning|danger|info"}}` or Django messages with `toast-*` tag. Auto-dismisses after 5s, manual close button. Uses vanilla JavaScript (no Alpine.js dependency).
- **command_palette**: press <kbd>⌘K</kbd> (or <kbd>Ctrl+K</kbd>) to open. Searches all navigation entries from the side menu (indexes `.wm-menu-link`). Requires Alpine.js and `static/js/command_palette.js`. Load `command_palette.js` before `alpine.min.js` (both `defer`) so `Alpine.data("wmCommandPalette")` is registered on `alpine:init` before Alpine starts. The vendored Alpine is the CSP build: template expressions use bare names only (no dotted paths, assignments or calls with arguments), so rows are rendered from escaped HTML built in `command_palette.js`.

### Rules
- Words: write "colour", "Sign in" / "Sign out" and "GM notes". Do not change game text or code names.
- Top bar: one row on desktop for every role, the full user name at 1400 px and wider, an initials chip below that (tooltip and screen-reader name carry the full name). The character dropdown submits on change (a `<noscript>` Switch button is the fallback). Every page starts with a skip link to `main#main`. Icon-only buttons (menu, close) carry a tooltip. Below 576 px the character switcher shows the portrait only, and the name stays in the accessible name ("Acting as Aria") and a tooltip; the club name takes the freed room. With one club the club name is plain text at every width, with no dropdown. The side menu keeps "Your clubs".
- Touch targets: below 576 px every `.btn`, input, select, `.nav-link` and `.dropdown-item` is at least 44 px high. Desktop stays compact.
- Page width: `{% block main_class %}wm-main--narrow{% endblock %}` caps a page at 72 rem. The default is full width with token gutters.
- The top bar must fit at 390 px with no horizontal overflow. Check it with `scripts/screenshots.py`.
- Every page extends `base.html`; no Django admin header. Check with `scripts/screenshots.py`.
- Every page has exactly one `h1`, from `components/page_header`. Themed pages (sheet, print) use an allowlist with reasons.
- A row action shows a word. Use worded buttons (icon plus word), or one worded "Actions" dropdown per row when a row has more than two actions. Icon-only buttons stay only for close, menu and the bottom bar.
- No raw `|date:"..."` formats outside the shared format from S1. Use `|date`, `|date:"DATETIME_FORMAT"`, or the `coins` filter.
- Scrollable `pre` blocks have `tabindex="0"`.
- One `btn-primary` per rendered page (page-level). Modals have their own context.

## Audit top ten and the answer to each

| Audit id | Problem | Answer |
|---|---|---|
| A-36 | Batch review page is hard to use | Built from `page_header`, `card`, `data_table`, `badge`, `character_chip` and grouped buttons. Story 7 migrates it; the owner-approved sample is in the task. |
| A-01 | No shared page header | `page_header` |
| A-13 | Primary colour fails AA | `--wm-accent`, darkened (5.6:1), with `.btn-primary` overrides |
| A-17 | Top bar wraps to three rows at 390 px | Top bar: brand and toggler on row 1, controls on row 2 |
| A-11 | Forms are unstructured full-width stacks | `templates/forms/`, `form_layout`, `.wm-form`, `.wm-field` |
| A-07 | Tables have no alignment or empty state | `data_table` classes, `.num`, `.actions`, `data_table_empty` |
| A-03 | No page container | `wm-main` gutters and `wm-main--narrow` |
| A-05 | Fallback heading font, no type scale | Source Serif 4 and `--wm-text-*` |
| A-23 | Modals differ | `modal_frame` and shared `.modal-*` styles; full screen below `sm`; a sheet sits at the bottom |
| A-20 | Tables clip columns at 390 px | `wm-table-scroll` with an edge shadow and a hint |

## Guard-rail tests (U84)

The following automated tests enforce the rules above:

| Rule | Test | File |
|---|---|---|
| Every page extends `base.html` | `test_every_page_extends_base_html` | `accounts/tests/test_design_system.py` |
| No Django admin header | `test_no_django_admin_header` | `accounts/tests/test_design_system.py` |
| Exactly one `h1` per page | `test_every_page_has_exactly_one_h1` | `accounts/tests/test_design_system.py` |
| `td.actions` buttons have an icon and a name | `test_td_actions_are_icon_buttons_with_tooltip` | `accounts/tests/test_design_system.py` |
| No raw date formats | `test_no_raw_date_formats` | `accounts/tests/test_one_look.py` |
| Create, edit and confirm pages have a "Back to X" link | `test_create_edit_and_confirm_pages_have_a_back_link` | `accounts/tests/test_one_look.py` |
| Status uses the shared pill | `test_status_uses_the_shared_pill` | `accounts/tests/test_one_look.py` |
| Empty values use the em dash | `test_empty_value_uses_the_em_dash` | `accounts/tests/test_one_look.py` |
| Empty lists use `empty_state` | `test_empty_lists_use_the_empty_state` | `accounts/tests/test_one_look.py` |
| One print button per print page | `test_print_pages_have_one_print_button` | `accounts/tests/test_one_look.py` |
| Header uses `page_header` and the plus icon | `test_header_uses_page_header_and_plus_icon` | `accounts/tests/test_one_look.py` |
| House words (no "Log in", "Color", "Gm notes") | `test_house_words` | `accounts/tests/test_one_look.py` |
| Each checker catches a broken template | `test_each_rule_catches_a_broken_template` | `accounts/tests/test_one_look.py` |
| Scrollable `pre` has `tabindex="0"` | `test_scrollable_pre_has_tabindex` | `accounts/tests/test_design_system.py` |
| One `btn-primary` per page | `test_one_btn_primary_per_page` | `accounts/tests/test_design_system.py` |
| No OVERFLOW at 390px | `test_no_overflow_at_390px` | `scripts/test_screenshot_pages.py` (browser) |
| No CLIPPED `input.form-control` at 390px | `test_no_clipped_input_form_control_at_390px` | `scripts/test_screenshot_pages.py` (browser) |
| Design page axe contrast | `test_design_page_axe_contrast` | `scripts/test_console_sweep.py` (browser) |
| Console sweep clean at 1920,1280,768,390 | `test_no_console_errors_on_any_page` | `scripts/test_console_sweep.py` (browser) |