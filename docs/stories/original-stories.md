## Stories

**U1 Whitelist emails.** As an admin, I want to whitelist email addresses to be used for accounts, and assign those email addresses to player characters for the players to access. *(accounts, player_characters)*
- The whitelist belongs to a club; the same email can be whitelisted in more than one club.
- Whitelisting an email creates the account and shows the admin a temporary password to pass on (U18). If that email already has an account, from another club, it only adds the person to this club.

**U2 Log in and keep notes.** As a player, I want to be able to log in and add details to my character, so I can keep notes and stats and etc. *(accounts, player_characters)*

**U18 Create accounts without email.** As an admin, I want to create accounts for my club's players and game masters myself and hand them a temporary password, so the app never has to send email. On first sign-in the person must choose their own password. The temporary password is shown once. *(accounts)*

**U19 Reset passwords.** As an admin, I want to reset the password of a player or game master in my club, which gives them a new temporary password to choose a new one from and signs them out everywhere, so people who forget a password are not locked out. Because a password belongs to the person's account, I can do this only if I am an admin of every club they belong to; otherwise the site admin does it. The site admin can reset any account, including a club admin's. *(accounts)*

**U20 Change my password.** As a player, I want to change my own password while signed in. *(accounts)*

**U3 Loot.** As a player, I want my game master to award me loot (coins, items) that I can sell and buy with to available shops. *(player_characters, shops)*

**U4 Fresh shops.** As an admin, I want to change up the shops and items available between sessions, so players have fresh things to buy. *(shops, items)*

**U5 Always-open shops.** As an admin, I want there to be some shops that carry fixed generally-available inventory like torches and ropes that players can have available to buy. These are shops in a rotation with no close date. *(shops)*

**U6 Printable items.** As a player, I want to be able to print out items that I purchased so I have a reference while actually playing. *(player_characters, items)*
- A printout shows each item's name, description, traits, and other details. It is a cheat sheet for using the item in play, not a record of who owns it.

**U7 Consume items.** As a game master, I want to be able to mark players' items as consumed or spent, if they spend or use something in game (potion or coins, etc). *(player_characters)*

**U8 Coin denominations.** As a player, I want to have different denominations of coins, but have it auto-exchange when buying things so I can see my coins split out but do not need to suffer when buying. *(player_characters, shops)*
- The denominations are copper, silver, gold, and platinum, and amounts are stored in copper.
- The rates are 10 copper = 1 silver, 10 silver = 1 gold, 10 gold = 1 platinum.
- How amounts are shown follows U30: no platinum under 10,000 gp, and colour-coded denominations (U29).

**U9 Unlimited or limited stock.** As an admin, I want some items to be unlimited and some to have limited quantities at a given shop, so players can or cannot buy as many as they want. *(shops)*

**U10 Fun shops.** As an admin, I want to have a fun interface with rotating memorable shops, selling mixes of useful and not-useful items, because I want this app to be entertaining to players to entice them to use it more. *(shops)*

**U11 Donate.** As an admin, I want to set up a donate button to help me pay for all this. *(site-wide)*

**U12 Clubs.** As an admin, I want data segregated between groups (I like the term "club") so I can eventually have other people use this app too, or I could have multiple "club"s going at once, and keep the players and items and etc separated between the clubs. *(all apps)*

**U13 Ask for a fix.** As a player, I want to be able to message the club admins to manually evaluate and give me items, so if I remember something my character gathered but the game master forgot to add to my online inventory, a club admin can fix it. *(accounts, player_characters, items)*
- Messages are mostly free text, and are about the sender's selected character (U22, U25).

**U14 Manual adjustments.** As a club admin or game master, I want to be able to give and take items and money to and from players, so I can manually adjust their loot as needed. I need to be able to tag the give and take actions with notes and dates. *(player_characters, items)*
- Adjustments are recorded as new entries with a note and a date; earlier entries are never edited or deleted.
- The date defaults to the current date and can be changed to any date.

**U15 Private email.** As a player, I want my email address to only be visible to club admins, so other players cannot contact me via email without my permission. *(accounts)*

**U16 Hand over a character.** As a club admin, I want to transfer a character from one player to another, if needed, for example when a character turned evil and was handed over to the game master. *(player_characters)*
- Game masters can own characters too, so a character can be handed to a game master.
- A character stays in its club; it cannot move to another club.

**U17 Private inventories.** As a player, I want only the game masters, the club admins, and me to be able to see my characters' inventories, so other players cannot see what my characters are carrying. *(player_characters)*

