## Round 290: Session day for game masters (2026-12-24)

Game masters lost time or made mistakes on session day. These stories fix seating, the Club table, wrap-up, death, coin moves and cancel.

**U1450 Seat every character on one screen after the draw.** As a game master, I want to seat every character on one screen, so that I do not open one page per table. *(play_sessions)*
- One screen lists every character who played, with a table choice for each.
- Players do not choose a table and there is no seat limit.
- One save writes every seat.

**U1451 Keep a Maybe answer and warn on early attendance.** As a game master, I want a Maybe answer to stay as it is and a warning when I save early, so that I do not lose data or record a session too soon. *(play_sessions)*
- Saving attendance does not change a Maybe answer.
- Saving before the session starts shows a plain warning.

**U1452 The Club table stays out of the way.** As a game master, I want no spare Club table once a real table exists, so that the list does not fill with empty Draft tables. *(play_sessions)*
- A session with a real table shows no Club table.
- A session with no real table still has the Club table.
- Any game master can run the Club table.

**U1453 Pick another game master to run a table.** As a game master, I want to pick another game master for a table, so that a colleague can run it. *(play_sessions)*
- The "Who runs it?" list offers the other game masters of the club.
- The chosen game master sees and runs the table.

**U1454 Wrap-up: coins for everyone, quantity 1 and a warning on odd amounts.** As a game master, I want one coin entry for everyone, item quantity that starts at 1 and a warning on odd amounts, so that wrap-up is fast and safe. *(play_sessions)*
- One coin entry applies to every character at the table.
- A new item row starts with quantity 1.
- An odd amount shows a warning before I save.
- A row error shows once.

**U1455 Wrap-up: mark a character dead and see who can level up.** As a game master, I want a link to mark a character dead and a list of who can level up, so that I do not search for them. *(play_sessions)*
- The wrap-up page shows a "mark as dead" link only to people who may mark a character dead.
- The page lists the characters who can level up.

**U1456 Item search hint, review note beside Send back, safer Hand over.** As a game master, I want clearer item search, review and hand-over screens, so that I make fewer mistakes. *(play_sessions)*
- An empty item search says "Ask a club admin to add it."
- The review note sits beside the Send back button.
- Hand over asks for a confirm before it acts.

**U1457 A dead character on the player dashboard.** As a player, I want my dashboard to say a character died, so that I can start a new one. *(accounts)*
- The card says "Died on <date>".
- The card offers "Make a new character".
- The card hides "Level up ready" and "Visit the Town".

**U1458 A GM moves coins and items between characters, and passes on a dead character's things.** As a game master, I want to move coins and items between characters, so that a gift takes one form. *(ledger)*
- A move is one atomic write: a minus on the source and a plus on the target.
- The source must hold enough, or nothing moves.
- The target must be a living character of the same club.
- A dead character keeps its things until a game master moves or removes them.
- The target's owner gets a notice, and history shows who gave and who got.

**U1459 Players find their stall to trade.** As a player, I want a pointer to my stall, so that I can trade by selling. *(shops)*
- Pages that talk about trade link to my stall.
- Players cannot move items or coins between characters.

**U1460 Cancel a session safely, and undo it.** As a game master, I want a confirm page and an undo for cancel, so that a wrong click is not final. *(play_sessions)*
- Cancel opens a confirm page and acts only after I confirm.
- I can undo a cancel.
- The cancel email also reaches Maybe and unanswered members.

**U1461 Past sessions of this month on the phone list.** As a player, I want past sessions of this month on the phone list, so that I see the whole month. *(play_sessions)*
- Past sessions of the month show on a phone.
- Each is marked as past.
- They sit above the upcoming sessions.

**U1462 Last session card shows your own table and no-shows; roster print header.** As a player, I want the last session card to show my own table and no-shows, so that the card is about me. *(play_sessions)*
- My own table comes first.
- No-shows show on the card.
- The roster print header shows the session name, date and table.
