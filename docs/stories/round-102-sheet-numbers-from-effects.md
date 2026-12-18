## Round 102: feats and features change sheet numbers (2026-12-18)

A feat, feature or option lists effects. The app works out the sheet numbers from the player's choices, shows the working and lets the owner, a GM or a club admin add an adjustment line.

**U625 A feat or feature changes my sheet numbers.** As a player, I want the feats and features I pick to change my skills, saves and other numbers, so that I do not work them out by hand. *(character_build)*
- A feat, feature or option holds up to 8 effects. Each effect names a number and an amount.
- Skills and saves add every effect. Hand-entered numbers add only effects from picks made after the switch.

**U626 Existing characters keep their numbers on the day of the switch.** As a player, I want my sheet to stay the same on the day of the switch, so that no number counts twice. *(character_build)*
- A pick made before the switch, and a granted feature, add nothing to a hand-entered number. They show "In the hand-entered number".
- A choice that would add nothing is not pending.

**U627 Each sheet number shows its working.** As a player, I want to see how each number is worked out, so that I can trust it and find a mistake. *(character_build)*
- Each number shows its base, each effect line and any adjustment line.
- A blank base shows a dash.

**U628 I add an adjustment line to any sheet number.** As a player, a GM or a club admin, I want to add a plus or minus with a note to a number, so that the sheet matches the table when the rules do not. *(character_build)*
- One adjustment for each number, a whole number with a note of 1 to 200 characters.
- The history of adjustments is append-only.

**U629 A club admin sets effects on feats, features and options.** As a club admin, I want to set the effects of a feat, feature or option, so that my club's rules change the sheet numbers. *(character_options)*
- The admin form lists effects as plain rows and checks every limit.

**A93 Agents read and propose effects.** As an agent, I want to read effects and propose them, so that I can help a club fill in its feats and features. *(agent_access)*
- The feat and option feature tools return effects. The change kinds accept them.
- `get_character` returns the worked numbers and the choices that lack parts.

**U630 I choose the parts of a choice, such as an Ability Score Improvement.** As a player, I want to choose the abilities of an Ability Score Improvement, so that the feat changes my scores. *(character_build)*
- The picker asks for each part. A part past the cap is refused.

**U631 I see what a pick changes before I confirm it.** As a player, I want to preview a pick, so that I know what it does to my numbers. *(character_build)*
- Preview shows each effect in plain words and each number before and after. Confirm saves the pick.

**U632 I can undo my own choice for 24 hours.** As a player, I want to undo a pick I made today, so that a mistake does not need a GM. *(character_build)*
- The owner can undo a pick for 24 hours while the character can act. A GM or club admin can change any pick at any time.

**U633 SRD feats and features come with their effects.** As a club admin, I want the SRD feats and features to carry their effects, so that they work with no set-up. *(character_options)*
- The SRD seed fills a blank effects list and never overwrites a club's list.

**U634 The combat box, print pack and slips show the worked numbers.** As a player, I want the printed pages to show the worked numbers, so that paper matches the screen. *(player_characters)*
- AC, max HP and passive Perception show the worked value.
- A blank number shows a dash on the sheet and pack. A slip leaves it out.
- A number that was entered by hand stays the same on the day of the switch.

**U635 The club ledger and People list read well on a phone.** As a club admin, I want each ledger entry and each member to show as a labelled card on a phone, so that no text is cut off. *(ledger)*
- Ledger and downtime point rows stack as cards below 576 px.
- Ledger filters show one per row.
- People actions show words.
