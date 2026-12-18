## Round 92: an easier start (2026-12-17)

New and casual players need help to start. A player joins by link, makes a character in three steps and sees what to do next. Phones get a bottom bar, session times show on the player's clock, and two jargon labels become plain words. Everything stays club scoped. Nothing here is for Discord.

**U549 Make my first character in three short steps.** As a new player, I want to make my first character in three short steps, so that I can start without a long form. *(player_characters, starting_equipment)*
- "New character" opens the guided steps for everyone. Each step links to the full form.
- Step 1 asks for the name and pronouns. Step 2 asks for class, species and background; "Other" free text stays.
- Then the existing starting-gear flow runs. The character is level 1.
- Abilities and combat stay blank. The to-do list asks for them later.

**U550 The full character form shows ability help once.** As a player, I want the full character form to show the ability help once, so that the form is shorter and easier to read. *(player_characters)*
- The ability help text shows once per group, not under every field.
- No model or migration changes.

**U551 The dashboard starts with the next session and my to-do list.** As a player, I want my dashboard to start with the next session and my to-do list, so that I see what to do now. *(accounts)*
- Order: next session card with the RSVP, the to-do list, recent awards, character header, then the other cards.

**U552 One to-do list instead of Quick actions, Quests and Downtime cards.** As a player, I want one to-do list instead of the Quick actions, Quests and Downtime cards, so that the dashboard does not repeat itself. *(accounts)*
- The Quick actions, Quests and Downtime cards are gone.
- "Sell junk" and "Turn in quests" rows open the same modals as before.
- Downtime rows link to the downtime board.
- "Buy potions" is a small link under the to-do list.

**U553 A bottom bar on my phone.** As a player on a phone, I want a bottom bar, so that I can move around with my thumb. *(core)*
- Below 768px wide, a bottom bar shows Home, Character, Town, Sessions and More. The top-bar shortcuts hide.
- A feature the club turned off drops its item. "More" opens the side menu.
- The bar covers no page content. The current page's item is marked for screen readers.

**U554 The home page shows the app.** As a visitor, I want the home page to show the app, so that I know what it does before I sign up. *(core)*
- One plain sentence explains open-table club play: "Many players share one world, and each session is a new group drawn from the club."
- Three screenshots from the demo club show the Town, the quest board and a character sheet.
- Each image is under 200 KB and has alt text that says what it shows.

**U555 A club admin makes an invite link and QR code.** As a club admin, I want to make an invite link and a QR code, so that people can ask to join without me typing their email. *(accounts)*
- I pick 1, 7 or 30 days (default 7) and an optional label.
- I can switch a link off at any time. A switched-off or expired link shows "This link no longer works".
- Invite links are off in demo mode.

**U556 Join a club from an invite link.** As a player, I want to join a club from an invite link, so that I can start without waiting for an admin to add me. *(accounts)*
- A signed-in person asks to join in one click.
- A new person makes an account with email, display name and a password that meets the existing rules. Changed by U585: a new account confirms its email first.
- The join page and the sign-up are rate limited.
- One pending request per person and club.

**U557 A club admin approves people who asked to join.** As a club admin, I want to approve or decline people who asked to join, so that I choose who plays in my club. *(accounts)*
- A "Waiting to join" page, linked from People with a count, lists the requests.
- The plan's player limit is checked on approve.
- A declined person can ask again with a new link. Changed by U586: an approved person gets an email, and the club also shows on their home page.

**U558 An existing account accepts before it joins a club.** As a person with an account, I want to accept or decline before a club adds me, so that no club adds me without my consent. *(accounts, mail)*
- When a club admin adds an existing account by email, it makes an offer, not a membership.
- I accept or decline on my home page or from the email link. The offer keeps the roles and character name and expires in 14 days.
- The player limit is checked when the offer is made and again on accept.
- A new account (temporary password flow) works as before.

**U559 Session times in my own time zone.** As a player in another time zone, I want session times in my own time as well, so that I do not convert them myself. *(play_sessions)*
- When my browser zone differs from the club zone, "(7:00 PM your time)" follows the club time.
- When the zones match, only the club time shows.
- Plain-text emails keep the club time only.

**U560 "Invited people" instead of "Whitelist".** As a club admin, I want the People pages to say "Invited people" instead of "Whitelist", so that the words are plain. *(accounts)*
- The pages and the menu say "Invited people". The new path is `accounts/invited/`.
- The old `whitelist/` path redirects (301).
- The shop buy mode "Whitelist only" does not change.

**U561 "Pets" instead of "Corral".** As a player, I want the pet pages to say "Pets" instead of "Corral", so that the words are plain. *(pets, accounts)*
- The pages, the menu and the feature text say "Pets". The new path is `pets/mine/`.
- The old `pets/corral/` path redirects (301).
