## Round 212: starter content for a new club (2026-12-23)

A new club starts with one small example on each main page, and a club admin can review it.

**U1053 New clubs get starter content once.** As a game master of a new club, I want each main page to start with one small example, so that my players and I can see how it works before I write my own. *(club)*
- A new club gets the starter pieces its plan has the feature for. Existing clubs get nothing.
- A club that moves from Free to a plan with the feature gets the missing pieces once, unless a club admin already made content of that kind.
- Every piece is ordinary content that a club admin or game master can edit or delete.
- A new Free club gets the downtime action, the rumour and the goal. A new Plus club gets all six pieces.
- A second new club does not change the first.

**U1054 Odd Jobs Around Town starter downtime action.** As a player in a new club, I want a ready downtime action, so that I can try downtime before the game master writes one. *(downtime)*
- The action is named "Odd Jobs Around Town". It costs 1 point and has no start or end date.
- Its wheel has five outcomes: A slow day, Honest work, Double pay, A grateful patron and Paid in stock.
- The weights are 10, 40, 25, 10 and 15, and they sum to 100.
- The rewards are 2 gp, 5 gp, 10 gp, 25 gp and 1 Potion of Healing.

**U1055 Torches for the Watch starter quest.** As a player in a new club, I want a simple starter quest, so that I learn to buy an item and turn it in. *(quests)*
- The quest is named "Torches for the Watch". It asks for 5 Torch and pays 5 gp.
- A character can do it once. It has no start or end date.
- The reward is more than the torches cost, on purpose.

**U1056 The Bricked-Up Door starter mini adventure.** As a player in a new club, I want a ready mini adventure, so that I can see how choices and ability checks work. *(mini-adventures)*
- The mini adventure is named "The Bricked-Up Door". It costs 2 points, has no start or end date, and has one scene with three choices.
- Choice 1, "Take the bricks out one by one", needs nothing. Choice 2, "Put your shoulder to it", needs Strength 13 or higher. Choice 3, "Listen at the wall first", needs Wisdom 13 or higher.
- Each choice has a wheel of four outcomes, and each wheel's weights sum to 100.
- The rewards are coins, Potion of Healing and Healer's Kit, as the owner approved.

**U1057 A small starter map.** As a player in a new club, I want a small map to explore, so that the map page is not empty. *(map)*
- The map is named after the club's town, or "The Town" if there is no better source.
- The town sits on the centre tile and is the safe town.
- Three named locations sit on tiles next to it: "The Old Watchtower", "The Mill" and "Barrow Hill". Each has a one-line description.
- The locations have no encounters, credit, visits or found marks, so deleting one has no side effects.

**U1058 A starter rumour.** As a player in a new club, I want one rumour on the board, so that I see what a rumour looks like. *(rumours)*
- The board shows: "Lights were seen at the old watchtower. Nobody has lived there for years."
- It has no author shown, or the club as author. It uses no fake member.

**U1059 A notice board starter goal.** As a member of a new club, I want one small club goal, so that I see how the club pools items. *(goals)*
- The goal is named "A notice board for the town square". It says: "The town square needs a notice board, so everyone can see what work is going."
- It needs two or three cheap items that the General Store stocks, in small amounts.
- The total is under 10 gp. It has no reward beyond the default.

**U1060 Look over your starter content.** As a club admin, I want one page that lists my starter content, so that I can keep, change or remove each piece. *(club)*
- Each starter piece, including each of the three map locations, carries a "Starter" mark that only game masters and club admins see. Players never see it.
- The page lists each piece with Keep, Edit and Delete.
- Keep clears the mark. Edit opens the normal edit page and clears the mark on save. Delete asks once, then removes the piece.
- The First steps step "Look over your starter content" is done when no piece carries the mark. A player cannot open the page.

**U1064 Know what a starter delete removes.** As a game master looking over the starter content, I want to know what a delete removes, so that I am not surprised. *(club)*
- The map row and its delete confirm step say "Deleting this map also deletes its N locations".
- After the map or the watchtower is deleted, the starter rumour row shows a note that it mentions a place that is gone. It keeps its Edit link and is not deleted.
- "Add a downtime action" is done only when the club has a downtime action without the Starter mark. Superseded by U1410.
