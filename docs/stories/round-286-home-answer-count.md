## Round 286: Home answer count matches the session page (2026-12-25)

The club home line "Before the next session" counted only members who own a character. The session page "Answers" card lists every member.

**U1430 The home answer count matches the Answers card.** As a game master or club admin, I want the home "yes" and "not answered" numbers to equal the session page "Answers" card, so that a club with no characters yet shows true numbers. *(play_sessions, accounts)*
- A member with no character counts as yes, maybe, no or not answered.
- A deactivated member is not counted.

**U1431 One shared member set feeds both views.** As a game master, I want the home line and the "Answers" card to use one function for their members, so that the two never drift apart. *(play_sessions)*
- `answer_card_members` gives the member set for both.
- A player's views do not change.
