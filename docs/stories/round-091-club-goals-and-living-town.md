## Round 91: club goals and a living town (2026-12-16)

A game master sets a club goal. Players give coins, items and downtime points from their characters. A full goal opens a reward and changes the Town street. The Town sky follows the club's clock. Everything stays club scoped, and coins and items never move between characters.

**U540 A GM sets a club goal.** As a game master, I want to set a club goal such as "Rebuild the bridge", so that players who never share a session build something together. *(goals)*
- A game master or a club admin creates the goal. It needs coins, any number of the club's items, and downtime points. At least one need is above zero.
- The needs can change only until the first gift. The name, description, building and street position can change at any time.
- A game master can close an open goal. Gifts to it stay spent.

**A92 A club admin turns club goals off.** As a club admin, I want to turn club goals off for my club, so that my club sees only the features it uses. *(accounts, goals)*
- "Club goals" is a club feature. It is on for every club by default, on every plan.
- When it is off, the goal pages, the goals link and the goal buildings on the Town street are hidden. The data is kept.
- The warning before I turn it off lists the open goals.

**U541 Players give to a club goal from their character.** As a player, I want to give coins, items and downtime points from my character to a club goal, so that what I saved has a use the whole club sees. *(goals, ledger, downtime)*
- A player gives from their own living, active character in the club. A game master gives only from their own characters.
- A gift is capped at what the goal still needs. The page says what was capped.
- The balance is checked again when the gift is saved. A gift is spent and cannot be undone. Coins and items never move to another character.
- While downtime is off, the points part cannot be given, and the goal page says so.

**U542 A club goal finishes once.** As a game master, I want a goal to finish by itself when its last need is met, so that I do not have to watch it. *(goals)*
- The goal finishes automatically when every need is met.
- It finishes once, even when two people give at the same moment.
- A finished goal takes no more gifts.

**U543 Everyone sees a goal's progress and who helped.** As a player, I want to see each goal's progress and who helped, so that I know what the club still needs. *(goals)*
- The goals list and the goal page show the progress as a percent, in text as well as a bar.
- The goal page lists each need with what was given and what remains.
- The goal page lists each character that gave, with their totals, in the order of their first gift.

**U544 The GM picks what a finished goal opens.** As a game master, I want to pick what a finished goal opens, so that the club's work earns a reward for everyone. *(goals, shops, quests, downtime, map)*
- I pick after the goal finishes, from closed shops, upcoming quests, upcoming downtime actions and map locations that the club does not see yet.
- Each pick opens today. A shop opens with no close date.
- I can add more picks later. Each target opens once per goal.

**U545 A map location shows to the whole club.** As a game master, I want a map location to show to every character in the club, so that a goal reward or a well-known place needs nobody to find it first. *(map, goals)*
- A location that a goal reward opens shows to every character in the club, with its tile.
- A game master can also set this on the location form.

**U546 The Town shows building work and finished goal buildings.** As a player, I want the Town street to show each club goal, so that the town changes with what the club builds. *(shops, goals)*
- A new goal takes the first free street position, usually a grey filler lot.
- An open goal shows a building site with the goal name and its progress, for example "62% built".
- A finished goal shows its real building and "Built by the club".
- A closed goal, or any goal while club goals are off, is hidden and leaves no blank lot.

**U547 The Town sky follows the club's time of day and season.** As a player, I want the Town sky to follow my club's time of day and season, so that the street feels alive. *(shops)*
- The time of day uses the club's time zone: dawn 5-7, day 7-18, dusk 18-20, night 20-5.
- The season follows the northern hemisphere by month: December to February winter, March to May spring, June to August summer, September to November autumn.
- The scenery is decoration. Screen readers skip it and print hides it.
- When the device asks for reduced motion, nothing moves.

**U548 Bunting hangs in the Town on session day.** As a player, I want bunting in the Town on session day, so that I see at a glance that the club plays today. *(shops, play_sessions)*
- Bunting shows when a session that is not cancelled starts today in the club's time zone.
- It shows only while the sessions feature is on.
