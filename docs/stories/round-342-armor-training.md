## Round 342: Armor and shield training (2026-12-26)

A club can record armor and shield training as an effect, and the sheet can tell which armor a character is not trained in.

**U1661 A feature can record armor and shield training.** As a GM, I want an armor training effect with light, medium, heavy and shield keys, so that classes and feats can grant training. *(characters)*
- The effect takes only the amount proficient and the condition always.
- The effect editor and the connector accept it, and refuse any other amount.

**U1662 The site knows which armor a character is not trained in.** As a player, I want armor outside my training to be found, so that the sheet can mark it. *(characters)*
- Training is known only when the starting class has weapon training and the club has armor training rows.
- A feat with medium and shield training removes the mark on medium armor and shields.

**U1760 Armor I am not trained in shows a Not trained tag.** As a player, I want a tag on armor and shields my character is not trained in, so that I know before I wear them. *(characters)*
- The Inventory row shows "Not trained" with a plain note, next to the AC preview or beside the Worn badge.
- A trained character sees no tag, and no number on the sheet changes.
