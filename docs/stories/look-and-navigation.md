## Look and navigation: stories from the first look (2026-11-11)

From the first run of a local build. M8, M12, M15 and M16 in the map section also came from it.

**U21 A finished look.** As anyone using the app, I want every page, starting with the sign-in page, to use one consistent, compact look based on the Bootswatch Journal theme for Bootstrap 5, so the app feels finished and does not waste screen space. *(site-wide)*
- The sign-in, first-password, and password-change pages are styled like the rest of the site.
- Pages are denser: less empty space, and tables and lists that fit more on screen, while staying usable on a phone.
- The theme is Bootswatch Journal (MIT license), chosen for its serif, storybook feel. Its files are served from the app itself so pages do not depend on a third-party site.
- Journal is roomier than admin themes, so dense pages (inventories, ledgers, shop stock, approval lists) use Bootstrap's compact table and form sizes to keep them tight.

**U22 Act as a character.** As a player, I want to pick one of my characters to act as from a dropdown in the top bar, so shops, buying and selling, moving items, quests, and requests use that character without me choosing it on every page. *(player_characters, accounts, shops, quests, map)*
- The dropdown appears only if I have more than one character in the current club. With one character, that character is always selected. With none, the top bar says so and pages that need a character tell me I don't have one.
- My selection is remembered per club across pages and sign-ins, and switching clubs switches to my selection for that club.
- Pages that act as one of my characters always use the selected one, with no character field of their own: buying, selling, quest turn-ins, and messages to the admins (U13). To act as another character, I switch it in the top bar (round 2, U25).
- Where a page involves a second character of mine, the selected character is the "from" side and I pick the other.
- Pages where I can pick several characters keep their picker and start with the selected character: the map (M8) and map requests (M12).
- If my selected character is handed to someone else (U16), my selection falls back to another of my characters.
- Game masters and club admins who own characters get the same dropdown. Selecting a character never limits their game master or club admin views.

**U23 Who I am.** As anyone signed in, I want the top bar to show my name and, if I have one, the character I am acting as (U22), so I always know who I am acting as. *(accounts, player_characters)*

**U24 Approvals waiting.** As a game master or club admin, I want an indicator in the top bar showing how many things in the current club are waiting for me to act on, so I notice them without checking each page. *(accounts, agent_access, map, items)*
- It counts what I am allowed to act on: proposed agent batches (A4), proposed catalogue items (A5), map requests for visits and discovered or explored credit (M12), and, for club admins, open messages (U13).
- Clicking it lists each waiting thing, grouped by kind, with a link to where I approve, decline, or handle it.
- The count disappears when nothing is waiting. Players never see it.
- It updates when I load a page; it does not need to be live.

