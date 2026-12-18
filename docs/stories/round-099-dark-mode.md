## Round 99: dark mode (2026-12-18)

The app gets a warm dark look. It follows the device, and a Theme switch in the site menu overrides it. Printing always gives a light page.

**U610 The app follows my device's light or dark setting.** As a player, I want the app to be dark when my device is dark, so that it is easy on my eyes at night. *(accounts)*
- With no saved choice, the page matches the device setting.
- The page never flashes light before it turns dark.
- A change of the device setting changes the page at once.

**U611 I choose Auto, Light or Dark in the menu.** As a player, I want to pick Auto, Light or Dark in the site menu, so that I control the look of the app. *(accounts)*
- The switch has a visible Theme label and works by keyboard.
- My choice stays in this browser, on every page.
- Auto removes the saved choice and follows the device again.

**U612 Text stays readable in dark.** As a player, I want every text colour to stay readable in dark, so that I can read the app at night. *(accounts)*
- Every text and background pair of the dark tokens passes 4.5:1.
- A test checks every pair.

**U613 Printing in dark mode prints a light page.** As a player, I want a printed page to be light, so that it saves ink and reads well on paper. *(accounts)*
- Print restores every light colour token.
- The theme script shows the light theme while the print dialog is open.

**U614 Coins, rarity and tags read well in dark.** As a player, I want coins, rarity labels and tags to read well in dark, so that I can tell items apart. *(items, ledger)*
- Each coin, rarity and tag colour has enough contrast on a dark page.

**U615 The quest board and the chalkboard work in dark.** As a player, I want the quest corkboard and the downtime chalkboard to look right in dark, so that they stay part of the game feel. *(play_sessions, downtime)*
- The board, notices and chalk text stay readable in dark.

**U616 Every other page reads well in dark.** As a player, I want every page to read well in dark, so that no page is a bright patch. *(core)*
- No page has a light card or white text on a light background in dark.
