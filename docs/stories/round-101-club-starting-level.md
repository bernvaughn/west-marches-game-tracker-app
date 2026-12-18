## Round 101: club starting level (2026-12-18)

A club picks the level new characters start at. It can also require it.

**U623 Set a suggested starting level for my club.** As a club admin, I want to set a suggested starting level, so that new characters begin at the level my table plays. *(accounts)*
- Club settings has a "Starting level" card with a level from 1 to 20.
- The new-character form defaults Level to it and says "This club suggests level N."

**U624 Require the starting level for new characters.** As a club admin, I want to require the starting level, so that players cannot pick another level. *(player_characters)*
- When the switch is on, the Level field is read-only and the note says the club requires it.
- The server rejects any other level. Existing characters keep their level.
