## Round 118: Passive Perception and initiative worked out on the sheet (2026-12-18)

**U713 Passive Perception is worked out from the Perception skill.** As a player, I want passive Perception to be 10 plus my Perception skill, so that it follows my Wisdom, proficiency and effects without a number I type by hand. *(character_build, player_characters)*
- Passive Perception is 10 plus the worked Perception skill, plus effects and an adjustment line.
- The working shows "10 + Perception" as the base.
- A blank Wisdom shows a dash.
- The character form no longer asks for a Perception bonus.

**U714 Existing characters keep their passive Perception on the day of the switch.** As a player, I want my passive Perception to stay the same after the change, so that no number on my sheet moves on the deploy day. *(character_build)*
- A stored Perception bonus that differs from the worked value becomes an adjustment line.
- The adjustment has the note "Perception bonus entered by hand" and a history row.
- An adjustment that already exists changes by the difference. A sum of 0 clears it.
- A blank bonus or a blank Wisdom moves nothing.

**U715 A feature can give advantage on initiative rolls.** As a club admin, I want an effect that gives advantage on initiative, so that features such as Feral Instinct show on the sheet. *(character_options, character_build)*
- The effect amount "advantage" is valid on initiative only and has no value.
- It shows as a line and adds no number to the total.
- A condition that is not met shows the line and does not give advantage.

**U716 Initiative shows on the sheet, the print pack and the slips.** As a player, I want to see my initiative, with advantage when I have it, so that I have it at the table. *(player_characters)*
- The combat box and the print pack show the initiative.
- The slips show an "Init" pill.
- Advantage shows after the number.

**U717 Improved Initiative gets the worked initiative and advantage.** As a game master, I want Improved Initiative to receive each character's worked initiative and advantage, so that I do not type them. *(play_sessions)*
- The modifier sent is the worked total.
- The advantage flag is sent only when set.
- The picker and send rows show advantage.

**A100 Agents see initiative advantage and propose the advantage effect.** As an agent, I want to read initiative advantage and propose the advantage effect, so that I can help a club admin set up features. *(agent_access)*
- The sheet numbers show whether initiative has advantage.
- An agent can propose the advantage effect on initiative.
