## Round 187: New player first hour (2026-12-23)

A new player can join a club, make a character, shop and take a downtime action on a phone.

**U919 A new character starts with downtime points.** As a club admin, I want each new character to start with downtime points, so that a new player can take a downtime action in the first hour. *(play_sessions, downtime)*
- Session settings has "Downtime points for a new character", from 0 to 10, default 2.
- Each new character gets the points once, with the note "Starting downtime points".
- A value of 0 gives nothing.

**U920 The Downtime page says how to earn points.** As a player, I want the Downtime page to say how to earn points, so that I know what to do with a balance of 0. *(downtime)*
- Under the balance the page says "Earn 1 downtime point: answer the RSVP for <session title>."
- A "Request points" link sits beside "Not enough downtime points."

**U921 After starting gear, the Town is one tap away.** As a player, I want to go to the Town after I choose starting gear, so that I can spend my coins at once. *(starting_equipment)*
- The reveal page has "Go to the Town" with the coin amount.
- The reveal page also has "Keep building".

**U922 Skipping class leads to the set-up list.** As a player, I want the set-up list when I skip the class, so that I do not land on the full edit form. *(player_characters)*
- A character with no class goes to the set-up list.
- One line says a class is needed for starting gear.

**U923 A plain line for each class, species and background.** As a player, I want one plain line for each class, species and background, so that I can choose without knowing D&D. *(character_options)*
- The guided steps show one line for the chosen option.
- A club admin can edit the text.

**U924 The dashboard list points at the Town and downtime.** As a player, I want the dashboard list to point at the Town and downtime, so that I find what to do next. *(accounts)*
- "Visit the Town" and "Spend your downtime points" come first.
- The junk tiles hide when I have no junk.

**U925 Password rules show before a failed try.** As a new player, I want to see the password rules before I type, so that my first try does not fail. *(accounts, mail)*
- The rules show on every form that sets a password.

**U926 An invite link can approve automatically.** As a club admin, I want an invite link that approves automatically, so that I do not approve each person by hand. *(accounts)*
- A club admin chooses this for each link.
- Plan limits still apply.
- A turned-off link still refuses.

**U927 A shorter shop page on a phone.** As a player, I want a shorter shop page on a phone, so that I do not scroll far to find an item. *(shops)*
- The header is short.
- Items show two to a row.
- Chips jump to each department.

**U928 The shop keeps my place after a purchase.** As a player, I want the shop to keep my place after a purchase, so that I can buy more. *(shops)*
- The "Bought ..." message stays in view.
- The page does not jump to the top.

**U929 A Sell button near the top of the shop.** As a player, I want a Sell button near the top of the shop, so that I can sell without scrolling. *(shops)*
- The button jumps to "Your inventory".

**U930 Shop icon buttons have text labels on a phone.** As a player, I want text labels on the shop icon buttons, so that I know what each one does. *(shops)*
- Shop description, switch shop and leave the shop have a text label on a phone.

**U931 Errors and previews scroll into view.** As a player, I want errors and previews to scroll into view, so that I see what changed. *(starting_equipment, character_build)*
- Starting gear choices and the ability score preview scroll into view.
- Focus moves there.

**U932 A player does not see Manage quests.** As a player, I want the quests page to hide Manage quests, so that I see only what I can use. *(quests)*
- A player has no Manage quests link.
- A game master still sees it.

**U933 Join and invite dates use the club's time zone.** As a player, I want join and invite dates in the club's time zone, so that the dates match my club. *(accounts)*
- The "Your clubs" waiting line uses the club's time zone.
- The Invites pages use the club's time zone.

**U934 No club menu while waiting for approval.** As a new player, I want no club menu while I wait for approval, so that I do not tap pages I cannot use. *(accounts)*
- A waiting person has no club menu button.
- A waiting person has no bottom bar.

**U935 Ability scores hint what the class needs.** As a player, I want a hint of what my class needs, so that I pick an ability score method with care. *(character_build)*
- One line above the method choice names the abilities the class needs.
