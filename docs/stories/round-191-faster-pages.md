## Round 191: faster pages (2026-12-23)

Pages do less repeated work. No page shows different content.

**U962 The character switcher costs the same for any number of characters.** As a player with several characters, I want the top bar to fetch coins, junk and downtime points for all of my characters in grouped queries, so that a page is not slower when I own more characters. *(player_characters)*
- The top bar fetches coins, junk and downtime points for all of my characters in grouped queries.
- The query count of a page is the same with two characters and with six.
- The switcher shows the same coins, junk and downtime points as before.

**U963 The approvals count is worked out once for each page.** As a game master, I want the page to work out my approvals count once, so that my pages load fast. *(accounts)*
- A game master's page does not repeat the approvals lookup for each part of the page.
- The side menu and the approvals notice show the same count as before.
- A change that I save shows in the count on the next page.

**U964 The sheet loads only the tab you open.** As a player on a phone, I want the sheet to load only the tab that I open, so that the sheet opens fast. *(player_characters)*
- Another tab loads when I tap it.
- The address shows the tab. A reload or a shared link opens the same tab.
- Each tab is a working link with JavaScript off.
- The printed sheet holds every tab.

**U965 The shop loads a pack's contents when you open it.** As a player, I want a shop to load a pack's contents when I open the pack, so that the shop page loads fast. *(shops, items)*
- A pack's contents load when I open the pack, and show the same items as before.
- With JavaScript off, the opened pack links to the item page.
- A player does not see game master details of an unknown item in the contents.

**U966 A shop with no enchanting does no enchanting work.** As a player, I want a shop to do enchanting work only when it sells enchantments, so that every shop loads fast. *(shops, items)*
- A shop with no live enchantment line runs no enchanting query.
- A shop with live enchantment lines works out all lines together.
- Each enchantment line offers the same base items as before.

**U967 The site ships only the icons it uses.** As a player on a phone, I want the site to send only the icons that it uses, so that the first page loads fast. *(accounts)*
- The icon file holds only the icons that the site names.
- A test fails when a template or script names an icon that the small file lacks.
- A test fails when the small file is stale, and gives the command to rebuild it.

**U968 The dashboard and the Downtime page batch their lookups.** As a player, I want the dashboard and the Downtime page to batch their lookups, so that both pages load fast. *(accounts, downtime)*
- Each costs under 40 queries on the demo data.
- The dashboard shows the same cards and numbers as before.
- The Downtime page shows the same actions and awards as before.

**U969 The server logs slow requests.** As a club admin who runs the server, I want the server to log each slow request, so that I can find a slow page. *(config)*
- A request over one second writes one line: URL pattern, status, time and query count.
- The line holds no personal data and no query text.
- The line holds the URL pattern, not the address, and no query string.
- A setting changes the limit, and 0 turns the log off.
