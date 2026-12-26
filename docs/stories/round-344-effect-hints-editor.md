## Round 344: The editors show the effect hint (2026-12-26)

The feature and feat editors show a hint when the text states a rule that no effect carries.

**U1750 The editor shows a hint for a rule in the text.** As a GM, I want a hint above the effect rows when the text states a rule, so that I know the sheet ignores it. *(characters)*
- A feature or feat with the text and no matching effect shows the hint, the matched words and two buttons.

**U1751 One tap adds the effect.** As a GM, I want Add this effect to fill a row, so that I do not build it by hand. *(characters)*
- The first blank row holds the effect. Nothing saves until Save. The hint is gone after.

**U1752 A matching effect hides the hint.** As a GM, I want no hint when an effect carries the rule, so that I am not nagged. *(characters)*
- A saved or posted row for the same target removes the hint.

**U1753 Dismiss hides the hint for good.** As a GM, I want to dismiss a hint, so that it stays hidden for that feature. *(characters)*
- The key is saved. The next visit shows no hint. A create form has no Dismiss.

**U1754 The feat modal does the same.** As a GM, I want Add this effect and Dismiss to work in the feat modal, so that I stay in it. *(characters)*
- The modal re-renders in place and keeps my edits.
