## Round 193: plain wording (2026-12-23)

The site spells out its shorthand, uses one name for each thing, and says what to do next.

**U986 Coin units are spelled out.** As a player new to D&D, I want each coin unit to tell me its full name, so that I know what "gp" means. *(ledger, shops, player_characters)*
- A tap or a hover on "pp", "gp", "sp" or "cp" shows "platinum pieces", "gold pieces", "silver pieces" or "copper pieces".
- A screen reader reads the full words. The unit is not a tab stop.
- Player pages that write a unit by hand, and player scripts that build coin text, show the same full names.
- Plain-text amounts in messages, emails and `title` attributes keep the short unit.

**U987 What's this? on character stats.** As a player new to D&D, I want a small "?" control beside each stat label, so that I can read what the stat means. *(core, player_characters, character_build, play_tracker)*
- The control is a button named "What is <label>?". It opens one sentence of 20 words or fewer, with no rules jargon.
- It covers XP, level, AC, HP, ability score, ability modifier, saving throw, skill, proficiency bonus, initiative, passive perception, speed and carrying capacity.
- It opens with a click, a tap, Enter or Space. Escape, a second press or a press elsewhere closes it.
- The bubble does not move the page layout and stays inside a 390px screen. The printed sheet hides the control.
- The sheet, the character builder and the play tracker show it.

**U988 One name for who to ask.** As a player new to D&D, I want the site to use one name for the person to ask, so that I do not guess who can help. *(accounts, mail, character_build, character_ac, spells, starting_equipment)*
- The text says "your game master" when a game master can do the action.
- The text says "a club admin" when only a club admin can do it. It never says "the club admin" or "your club admin".
- Player pages spell out "game master". A page for game masters or club admins may keep "GM".
- A plural form stays only where the text names the group that receives a message.

**U989 One name each: quest, start and history.** As a player new to D&D, I want one name for each thing, so that I do not think two words mean two things. *(quests, downtime, ledger)*
- Quest text says "quest" only. It does not say "notice" or "board". The page title stays "Quests".
- The downtime thing is a "downtime action" and the verb is "Start". "Job" is gone. "Spend" stays only for the cost in points.
- My money record is "history", as in "History of <name>" and "Recent history". The club-wide page for game masters and club admins keeps "Ledger".

**U990 Plain messages and a no-access page with a way on.** As a player new to D&D, I want each error to say what happened and what to do, so that I am not stuck. *(player_characters, character_build, play_sessions, downtime, starting_equipment, mail, accounts, items)*
- A message that a player can reach has two short sentences: what happened, then what to do.
- The level-up message is "You cannot level up right now. Open your sheet again and check your XP."
- "Invalid form data." becomes "That did not save. Check the form and try again."
- The no-access page says "This page is for someone else, such as another player or a game master."
- The no-access page offers "Back to home", "Switch character" when I have a club, and "If you think you need this page, ask your game master."

**U991 Calendar times in the club's zone and mine.** As a player new to D&D, I want the calendar to show each time in the club's zone and in my own, so that I arrive at the right hour. *(play_sessions)*
- The calendar page says "Times are in <zone name>." It does not say "Times are UTC."
- My own time shows beside a session time when it differs from the club's time.
- The feed note says "Your calendar app shows each session in your own time." The feed output does not change.
