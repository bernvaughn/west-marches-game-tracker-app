## Round 340: AC can be a base number plus an ability (2026-12-26)

A feature can set AC to a base number plus one ability modifier in light or no armor.

**U1640 A feature can give base AC plus an ability modifier.** As a GM, I want an AC effect of "12 + Constitution modifier", so that features like this one work on the sheet. *(characters)*
- The amount base_ability takes a base from 1 to 20 and requires an ability.
- Dexterity is not added.

**U1641 The effect works in light or no armor with no shield.** As a GM, I want a condition for light or no armor and no shield, so that the rule matches the feature text. *(characters)*
- It holds with no armor, or armor that allows full Dexterity, and no shield.

**U1642 The effect is not used in medium or heavy armor or with a shield.** As a player, I want the AC panel to say why, so that I understand my AC. *(characters)*
- The panel note reads "Needs light or no armor and no shield".

**U1643 The AC panel shows the worked line.** As a player, I want to see "12 + 2 Con", so that I can check the sum. *(characters)*
- A blank ability score shows "12 + Con" and the effect is not chosen.

**U1644 Bad base-plus-ability effects are refused.** As a GM, I want clear errors, so that I cannot save a broken effect. *(characters)*
- It is refused on another target, without an ability, or with a value out of range.
