## Round 110: phone polish for players (2026-12-18)

Fifteen small stories make the app feel finished on a phone: the bottom bar, the top bar, the buy sheet, the dashboard order, labelled actions and Town.

**U683 The More tab looks like the other tabs in the bottom bar.** As a player on a phone, I want the More tab in the bottom bar to look like the other four tabs, so that it feels finished and I trust it. *(core)*
- It has no background and no border.
- Its colour, font and icon size match the other tabs.
- It is never marked active.

**U684 On a phone the top bar shows my character's portrait and the club name.** As a player on a phone below 576 px, I want the character switcher to show my portrait only and the club name to take the freed room, so that the top bar fits without wrapping. *(core)*
- The character switcher shows the portrait only below 576 px.
- The name stays in the accessible name ("Acting as Aria") and a tooltip.
- At 576 px and up nothing changes.

**U685 With one club, the top bar shows the club name without a switcher.** As a player with one club, I want the club name as plain text at every width, with no dropdown, so that the top bar stays short. *(core)*
- With one club the club name is plain text at every width, with no dropdown.
- With two or more clubs the switcher stays.
- The side menu keeps "Your clubs".

**U686 The buy sheet tells me in one sentence what I get and pay.** As a player on a phone, I want the buy sheet to lead with one sentence naming what I get, what I pay and what I have left, so that I can buy at a glance. *(shops)*
- The sentence reads "{units} for {total}. You will have {after} left."
- Example: "1 Healing potion for 50 gp. You will have 0 gp left."
- When short: "You need {shortfall} more.", with the danger tone and an icon.
- The junk line shows only when the player is short and has junk: "Your junk would sell for {value}."

**U687 I set the quantity with a stepper, and price details fold away.** As a player on a phone, I want a quantity stepper with minus and plus buttons of 44 px or more, with price details under "Price details", so that I can set the quantity and still see the price. *(shops)*
- The label is "Quantity" for a one-unit bundle, otherwise "Bundles of {n} {unit}".
- Minimum 1. Maximum is the stock left, or none when stock is unlimited. Typing still works.
- A closed `<details>` with the summary "Price details" holds plain words: "Price each", "Usual value", "This shop charges {n}% of the usual value", the "vs base" text, "Left in stock", "You have".

**U688 On a phone the buy sheet is only as tall as its content.** As a player on a phone below 576 px, I want a buy sheet to sit at the bottom and be only as tall as its content, up to 90 dvh, so that it does not cover the page. *(shops)*
- Below 576 px a buy sheet sits at the bottom and is as tall as its content, up to 90 dvh.
- It is opt-in by the class `wm-modal-sheet`. Only the two buy sheets opt in.
- Other modals stay full screen.

**U689 The stall buy sheet reads the same way as the shop buy sheet.** As a player on a phone, I want the player stall buy sheet to get the same sentence, stepper, "Price details" and sheet as the shop buy sheet, so that buying from a stall feels the same. *(shops)*
- The stall buy sheet gets the same sentence, stepper, details and sheet as the shop buy sheet.
- Below 576 px it sits at the bottom and is as tall as its content, up to 90 dvh.

**U690 My dashboard starts with my character and my to-do list.** As a player on a phone, I want the dashboard to open with the character card and the to-do list, so that I see what to do next without scrolling. *(accounts)*
- The order is character card, to-do list, Upcoming sessions, Latest awards, then the other cards in provider order.
- The same order on a phone and a desktop.
- At 992 px and up the character card and the to-do list share a row, and Upcoming sessions spans the full row.

**U691 Latest awards and My messages show two rows and See all.** As a player on a phone, I want Latest awards and My messages to show two rows with a "See all" link, so that the card stays short. *(accounts)*
- Latest awards shows two rows; "See all" links to the character's ledger history.
- My messages shows two rows; "See all {n} messages" reveals the rest in the card.
- A player has no message list page, so "See all" stays inside the card.

**U692 Buying healing potions is an optional to-do.** As a player on a phone, I want "Buy healing potions" as an optional row under "Optional" on the to-do card, so that it does not count as work I must do. *(accounts)*
- It is an optional row under "Optional" on the to-do card.
- It does not count in the meter, the "N to do" badges or the celebration.
- It shows under the same condition as the old link.

**U693 Each inventory row has one Actions menu with worded actions.** As a player on a phone, I want one "Actions" menu per inventory row, with an icon and the word on every action, so that I know what each button does. *(characters)*
- One "Actions" menu per row; every item is worded: Favourite or Remove favourite, Use up or lose, Open, Mark as junk, Add note, Print card (Full page, Grid spot).
- A favourite item shows a star mark beside its name.
- Icon-only buttons stay only for close, menu and the bottom bar.

**U694 Inbox buttons say what they do.** As a game master, I want inbox buttons to show an icon and a word — Handled, Close, Reopen, Grant, Decline, Approve — so that I know what each one does. *(accounts)*
- Status and decision buttons show an icon and a word: Handled, Close, Reopen, Grant, Decline, Approve.
- The three "give" actions sit in one "Give" menu.
- The cell is not sticky.

**U695 A request pill says who acts next.** As a player on a phone, I want a request pill to say who acts next — "Pick an item", "Waiting for an admin to decide", "Waiting for a reply", "Answered" — so that I know what happens next. *(characters)*
- A player's request pill says who acts next, through `badge` or `status_badge`.
- Magic slot: "Pick an item", "Waiting for an admin to decide", "Picked".
- Starting request: "Waiting for an admin to decide", "Granted", "Declined".
- My messages: "Waiting for a reply", "Answered", "Closed".

**U696 On a phone, Town filters sit behind one Filter button.** As a player on a phone below 768 px, I want the Town tabs and kind chips behind one "Filter" button with the active count, so that the street stays readable. *(shops)*
- Below 768 px the tabs and kind chips sit behind one "Filter" button, with the active count ("Filter (2)").
- At 768 px and up they show as now.

**U697 Town building names wrap and empty lots are dimmed.** As a player on a phone, I want every building with a shop, stall or place to show its name, wrapping to at most two lines with no ellipsis, and filler lots dimmed, so that names stay readable. *(shops)*
- Every building with a shop, stall or place shows its name.
- Names wrap to at most two lines, with no ellipsis.
- Filler lots are dimmed and stay hidden from screen readers; they stay hidden on a phone.
