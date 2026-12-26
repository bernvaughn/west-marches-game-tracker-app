## Round 341: Feature text that states a rule gets a hint (2026-12-26)

The app can tell when a feature's text states a rule that no effect carries.

**U1645 Base AC text with an ability gives a hint.** As a GM, I want a hint when the text says "10 + your Dexterity modifier + your Charisma modifier", so that I can add the effect. *(characters)*
- The hint is an AC without armor effect that passes the effect check.

**U1646 Other rules in the text give hints.** As a GM, I want hints for AC bonuses, resistance, speed, initiative and Hit Point maximum, so that the sheet matches the text. *(characters)*
- Each pattern gives one hint, with a key per damage type.

**U1647 A situational sentence gives no hint.** As a GM, I want no hint for a temporary rule, so that I am not told to add a false effect. *(characters)*
- A sentence about rage, a duration, Wild Shape or a reaction is skipped.

**U1648 A covered or dismissed rule gives no hint.** As a GM, I want no hint when an effect carries the rule or I dismissed the hint, so that I am not nagged. *(characters)*
- A matching effect or a dismissed key removes the hint.

**U1649 A feature can store its dismissed hints.** As a GM, I want dismissed hint keys saved on the feature, so that they stay dismissed. *(characters)*
- Feats, option features and feature options hold the list.
