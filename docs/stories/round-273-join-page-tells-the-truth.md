## Round 273: The join page tells the truth (2026-12-24)

The join page said a club admin approves every request, even on a link that approves at once. It also counted people who never signed in.

**U1365 Confirming in the browser I signed up in signs me in.** As a new player, I want the confirm button to sign me in when I press it in the browser where I signed up, so that I do not meet a sign-in page right after I join. *(accounts)*
- In the sign-up browser, the confirm step signs me in.
- On an automatic approval I land on the club home and get no approved email.
- A confirm link opened in another browser signs nobody in.

**U1366 The join page says where my request is.** As a person who asked to join, I want the join page to say my request is waiting, so that I know it arrived. *(accounts)*
- In the same browser, the page says "Your request is waiting for a club admin."
- A signed-out visitor sees "Already asked? Sign in to see your request."

**U1367 Join text follows the link's approval setting.** As a person with an invite link, I want the pages and emails to say if I join right away, so that I know what comes next. *(accounts)*
- On an automatic link the pages and emails do not say that a club admin approves.
- The approved email says "A club admin approved" only when a person approved.

**U1368 The join page counts real players.** As a visitor, I want the player count to show real players, so that the club looks as big as it is. *(accounts)*
- The count leaves out admins, game masters and people who never signed in.
- The line shows at 3 or more players.
