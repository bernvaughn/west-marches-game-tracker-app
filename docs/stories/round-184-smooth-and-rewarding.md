## Round 184: smooth and rewarding (2026-12-23)

Actions answer in place, pages move smoothly and rewards get a real reveal.

**U884 Buying keeps my place.** As a player, I want buy something without losing my place on the page, so that the shop stays where I was. *(shops)*
- After a purchase the balance, the stock counts and the "Need x more" hints update with no reload.
- A toast says what I bought and focus stays on the same item.
- With JavaScript off the plain post and redirect still work.

**U885 Selling junk keeps my place.** As a player, I want sell junk and mark items as junk without a reload, so that I keep my place in the shop and on the sheet. *(shops)*
- Selling junk updates the shop blocks and shows a toast.
- Mark as junk updates the inventory in place.

**U886 Shop search and view keep the page and change the address.** As a player, I want shop search, the affordable filter and the shelves or table switch to change only the list, so that Back and a shared link still work. *(shops)*
- The header and shopkeeper do not reload.
- The address gains the search and filter values, and the script applies them on load.
- Typing replaces the history entry; the view switch adds one.

**U887 Inventory actions update the row.** As a player, I want use up, add note and open to change only that row and the coin total, so that I do not lose my place on the Inventory tab. *(player_characters)*
- The Inventory block reloads on a named event and the changed row flashes.
- The page, the tab and the scroll place stay.

**U888 RSVP answers update the card.** As a player, I want Yes, Maybe and No on the dashboard card and the session page to update with no reload, so that answering is quick on my phone. *(play_sessions)*
- The card shows the new answer and a toast says "Your RSVP has been saved."
- RSVP points are paid as now.

**U889 Quest turn-in updates the board.** As a player, I want turning in a quest to update the board in place, so that I can turn in several quests in a row. *(quests)*
- The board shows the new state with no reload.
- A toast shows the result and focus stays near the quest.

**U890 Rumour interest updates the row.** As a player, I want marking interest in a rumour to update that row in place, so that I keep my place in the list. *(quests)*
- The row shows the new interest with no reload.
- A toast confirms the change.

**U891 Giving to a club goal fills the bar.** As a player, I want the club goal progress bar to fill in place when I give, so that I see my gift count at once. *(goals)*
- The bar animates to the new total, and shows it at once with reduced motion.
- A toast confirms the gift.

**U892 Pages cross-fade.** As a player, I want pages to cross-fade instead of flashing, so that moving around the site feels smooth. *(site-wide)*
- The cross-fade takes about 150 ms, and the top bar and bottom bar hold still.
- A browser without support behaves as now.

**U893 Buttons show they are working.** As a player, I want a button that waits on the server to show a pressed state and a small spinner, so that I do not tap it twice. *(site-wide)*
- Every POST form and htmx request from a button shows the busy state.
- A button with data-no-busy opts out.

**U894 A faster first load.** As a player, I want the first visit to load fewer and smaller files, so that pages open fast on mobile data. *(site-wide)*
- Icons, styles and scripts load in smaller files, and area files load only on their pages.
- The PR shows requests and bytes before and after for the General Store and the dashboard.

**U895 Reward cards.** As a player, I want each reward to show as a card with icon, name and quantity, so that rewards look like rewards. *(rewards)*
- Rarer items get a glow in three tiers.
- With reduced motion the final state shows at once.

**U896 Container opening is a real reveal.** As a player, I want a container that shakes and opens, with items that pop out as cards, so that opening one feels special. *(rewards)*
- Coins count up, and Skip and Replay stay; Replay never calls the server.
- After Done, the new inventory rows are highlighted for a moment.

**U897 The downtime win lands.** As a player, I want the winning wheel slice to stand out and the reward to show as a card, so that a win feels like a win. *(downtime)*
- The winning slice is highlighted and the rest dim; a large label shows the result.
- An outcome with a chance of 10% or less gets a bigger moment.
- Take another job stays in view at 390px.

**U898 One reward moment for every reward.** As a player, I want quest rewards, session awards, starting gear, achievements and level ups to share one reveal, so that every reward feels the same way special. *(rewards)*
- All of them use the shared reward cards.
- The dashboard notice gains a See reward button that opens the reveal.

**U899 Optional touch and sound.** As a player, I want an optional short vibration and one sound switch for all reveals, so that I choose how much a reward shows. *(rewards)*
- Vibration is one 30 ms pulse and never with reduced motion.
- The sound switch is off by default and keeps an old on choice.
