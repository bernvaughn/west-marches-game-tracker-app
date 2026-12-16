## Round 31: smoother workflow between sessions (2026-12-01)

**P24 Session wrap-up: prefill downtime and show Done for loot.** As a game master, I want the session wrap-up panel to prefill the downtime points link with the characters who played and show a Done badge on the loot row when awards exist for the session, so I can finish wrap-up without checking each page. *(play_sessions, accounts, player_characters)*
- The "Downtime points" link carries `?characters=<pks of characters who played>`. If nobody played, it is a plain link.
- The loot row shows a "Done" badge when an award ledger entry dated the session's club-local day exists for a character who played.
- The downtime row never shows a badge (no ledger entry to check).
- The panel is only for game masters and club admins.
- This changes P21.

**P25 One Answers card on the GM session page.** As a game master, I want one Answers card that groups players by their answer and has a single "Answer for someone" form, so I can manage RSVPs and attendance without duplicate controls. *(play_sessions)*
- Players are grouped into Yes, Maybe, No, and Not answered, with their active characters shown as a hint.
- One "Answer for someone" form (member required) lets a GM set an answer for any player.
- Take attendance and Bringing buttons remain. Played names are shown after attendance.
- Players see no change; this is a GM/admin view only.
- This changes P5 and P14.

**U171 Session dates on the agenda calendar.** As a club admin, I want sessions to appear on the agenda calendar as one-day markers linked to the session page, so I can see session dates alongside rotations, quests, and downtime actions. *(shops, quests, downtime, play_sessions)*
- A fourth agenda item kind "session" is added, shown as a one-day marker linked to the session page (plain link, no modal).
- Cancelled sessions are left out.
- Sessions are placed by club-local date.
- A legend entry for sessions is added.
- The phone list shows a "Session" badge.
- This changes U70 and the P3 sentence "the agenda now shows sessions".

**U172 Notice when a GM decides a downtime or map request.** As a player, I want to be told when a game master approves or declines my downtime-point or map-credit request, so I know the outcome without checking the inbox. *(downtime, map, accounts)*
- When a GM or club admin approves or declines a downtime-point request (D4) or a map-credit request (M12, including bulk approve), the player gets a dismissible "Update" notice.
- Wording: "Your request for 1 downtime point for Borin was approved." plus "GM note: ..." when a note is given.
- Map request text uses the request kind label and never names a secret location.
- One notice per decision; a repeat decision sends no new notice.
- Inbox messages are excluded (they already show "View response").
- No model change; uses `PlayerNotice.Kind.GENERIC`.
- Refers to D4 and M12.

