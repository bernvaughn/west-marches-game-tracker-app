## Round 50: the club newsletter (2026-12-12)

Newsletter stories U290–U312 are built. Each session gets a pre-session issue and a post-session issue. The post issue carries the session recap plus suggested deaths and notable awards. A game master publishes each issue. Members read it on the site, in an archive, or in print. The newsletter can also go out by email. It builds on the sessions and wrap-up (Round 25, Round 31/33), the recap field on `PlaySession`, player RSVPs (Round 25), the ledger and item rarity, quests and rotations, the mail system (E-stories), the feature toggles (Round 45, U225, U236), and the side menu (Round 46, U239).

### Rules every story shares
1. **Two issues per session.** One pre issue and one post issue. Cancelled sessions have none.
2. **"The GM" is any game master or club admin.** Sessions have no GM field. All of them share the work and all get the reminder.
3. **A draft starts when a GM first opens the issue.** A missing draft counts as "not published". No job creates drafts.
4. **The recap is one field.** The post issue uses `PlaySession.recap`. Editing it in the issue or the wrap-up updates the same field.
5. **Suggestions match by the session's local day.** Deaths come from `CharacterStatusChange` (kind `died`). Awards come from `LedgerEntry` kind `award` with a rare-or-better item. The ledger has no session link.
6. **The GM keeps or drops each suggestion.** Dropped items stay dropped on refresh. The GM may add own lines.
7. **Publish freezes the content.** Publish records who and when and copies the chosen items into the issue. Later data changes do not rewrite it.
8. **Members only.** The issue page and the archive are for club members. The archive link sits in the side menu only.
9. **The newsletter toggle (Round 45) gates everything.** Off hides pages, archive, links, reminders and mail. Data is kept.

### Stories

**U290 Two issues per session.** As a game master, I want each session to have a pre-session issue and a post-session issue, so the club gets a newsletter before and after we play. *(sessions, mail)*
- One issue is one session plus one kind (pre or post). Cancelled sessions have none.
- Acceptance: a session with two issues shows both kinds; a cancelled session shows none.

**U291 Draft on first open.** As a game master, I want the issue to start as a draft when I first open it, so I can work on it without publishing. *(sessions)*
- A missing draft counts as "not published". No background job creates drafts.
- Acceptance: opening a new issue creates a draft; the dashboard shows it as unpublished until published.

**U292 Recap field shared with wrap-up.** As a game master, I want the post-session issue to use the session's recap field, so I edit it in one place. *(sessions)*
- The recap is `PlaySession.recap`. Editing it in the issue or the wrap-up checklist updates the same field.
- Acceptance: change the recap in the issue; the wrap-up row shows the new text. Change it in wrap-up; the issue shows the new text.

**U293 Suggested deaths.** As a game master, I want the post issue to suggest characters that died on the session day, so I do not miss any. *(sessions, player_characters)*
- Matches `CharacterStatusChange` kind `died` on the session's local day (club time zone). Shows name, level or class line, death note.
- Acceptance: a character with a death status change on the session day appears in the suggestions; one that died the day before does not.

**U294 Suggested awards.** As a game master, I want the post issue to suggest award entries from the session day that have an item of rare or better, so I can include notable loot. *(sessions, ledger, items)*
- Matches `LedgerEntry` kind `award` on the session day with an item whose rarity is rare, very_rare, or legendary. The ledger has no session link; the match is by date, as the wrap-up loot check does. Shows item, character.
- Acceptance: an award entry on the session day with a rare item appears; one with an uncommon item does not; one on a different day does not.

**U295 Keep or drop suggestions.** As a game master, I want to keep or drop each suggested death and award, and add my own lines, so the issue reflects what I want to highlight. *(sessions)*
- Each suggestion has a keep/drop toggle. Dropped items stay dropped when suggestions refresh. The GM may add free-text lines.
- Acceptance: drop a suggested death; refresh the page; it stays dropped. Add a custom line; it appears in the issue.

**U296 Pre issue: session details.** As a game master, I want the pre issue to show the session's date, time, place, and notes, so players know when and where. *(sessions)*
- Uses the session's `starts_at`, `ends_at`, `location`, and `notes`.
- Acceptance: the pre issue displays all four fields from the session.

**U297 Pre issue: RSVPs.** As a game master, I want the pre issue to list RSVPs by player, grouped yes, maybe, no, and not answered, so everyone sees who is coming. *(sessions, accounts)*
- Uses `PlayerRSVP` (one answer per member per session, Round 25). Groups: yes, maybe, no, not answered. Shows the member's display name. "Not answered" means members with no RSVP.
- Acceptance: an RSVP of yes puts the member in the yes group; a member with no RSVP appears in not answered.

**U298 Pre issue: new quests.** As a game master, I want the pre issue to list quests that start after the last session and up to this session, so players see what is new. *(sessions, quests)*
- Quests with `start_date` after the previous session's start (or ever, if none) and on or before this session's start.
- Acceptance: a quest starting between the last session and this one appears; one starting before the last session does not; one starting after this session does not.

**U299 Pre issue: closing shops.** As a game master, I want the pre issue to list shops whose rotation closes between now and the next session, so players know their last chance to buy. *(sessions, shops)*
- Shops in a rotation with a `close_date` after now and before the next session's start (or no next session).
- Acceptance: a shop closing tomorrow appears; one closing after the next session does not; one with no close date does not.

**U300 Preview before publish.** As a game master, I want to preview the issue in the same layout as the published page and the print, so I see exactly what members will see. *(sessions)*
- Preview matches the page layout and the print layout.
- Acceptance: the preview shows the masthead, all sections, and no edit controls.

**U301 Publish freezes content.** As a game master, I want publishing to record who and when and copy the chosen items into the issue, so later data changes do not rewrite the newsletter. *(sessions)*
- Publish sets `published_at`, `published_by`, and stores a frozen copy of the selected deaths, awards, and custom lines.
- Acceptance: publish an issue; change a character's death note; the published issue still shows the old note.

**U302 Correct a published issue.** As a game master, I want to correct a published issue and save it again without re-emailing, so I can fix a typo quietly. *(sessions, mail)*
- Saving a published issue updates the frozen copy. The email is not queued again.
- Acceptance: edit a published issue; save; the page shows the change; no new email is sent.

**U303 Issue page: members only.** As a member, I want the issue page to be members only with a masthead, so I know what I am reading. *(sessions, accounts)*
- Non-members are refused. The masthead names the club, the issue kind (pre or post), the session title, and the session date.
- Acceptance: a non-member gets a refusal page; a member sees the masthead with all four pieces.

**U304 Archive of published issues.** As a member, I want an archive of all published issues, newest first, with a filter for pre or post and a page of 12, so I can browse past newsletters. *(sessions)*
- Link only in the side menu. No top bar link.
- Acceptance: the archive lists published issues only; the filter toggles pre/post; pagination shows 12 per page.

**U305 Print layout.** As a member, I want a print layout with no menus and black on white, so I can print a clean newsletter. *(sessions)*
- The print CSS hides navigation, actions, and backgrounds. Page breaks do not split a block (masthead, each section).
- Acceptance: print preview shows no top bar or side menu; a long section does not break across pages; output is black on white.

**U306 Email an issue at publish.** As a game master, I want an optional tick at publish to email the issue, default off, using the existing mail system with kind `newsletter`, so members who opted in receive it. *(sessions, mail)*
- Uses the mail queue, the suppression list (`DoNotEmail`), and the one-click unsubscribe link. The `newsletter` toggle (Round 45) gates the feature.
- Acceptance: publish with the tick on; an `EmailMessage` kind `newsletter` is queued; with the tick off, none is queued.

**U307 Newsletter email preference.** As a member, I want a newsletter email preference, default on, shown in my email preferences, so I choose whether to receive the newsletter. *(mail, accounts)*
- `EmailPreference.Kind` gains `newsletter`. Default on. Respects the club's newsletter feature toggle.
- Acceptance: the preferences page shows a Newsletter toggle; a new member has it on; switching it off stops newsletter emails.

**U308 GM dashboard reminder.** As a game master, I want a dashboard reminder from 2 days after the session until the post issue is published, so I do not forget. *(sessions, accounts)*
- Appears for every game master and club admin. Stops when the post issue is published or after 14 days (the wrap-up window).
- Acceptance: a session ended 3 days ago with no post issue; the dashboard shows a reminder. Publish the post issue; the reminder disappears.

**U309 GM reminder email.** As a game master, I want a reminder email once, 2 days after the session, to every game master and club admin, sent only if the post issue is not yet published. *(sessions, mail)*
- Sent once per session. Deduped with `NoticeSent` (kind `newsletter_reminder`, key includes the session id). No email goes out if the post issue is already published at the 2-day mark.
- Acceptance: a session ends; 2 days later each GM and admin receives one email. Publish the post issue before day 2; no email is sent. A second run sends no duplicate.

**U310 Newsletter feature toggle.** As a club admin, I want the newsletter switch to hide pages, archive, links, dashboard reminder, and mail when off, while keeping data, so a club can disable the feature cleanly. *(accounts, sessions, mail)*
- Follows the Round 45 pattern. Sections follow their own switches: quests off = no quests section; shops off = no shops; sessions off = no newsletter.
- Acceptance: switch newsletter off; the issue URLs give the refusal page; the archive link disappears; the dashboard reminder stops; switch on; the same issues reappear.

**U311 No backfill at release.** As a club admin, I want existing clubs to see no reminders for old sessions at release, so release is quiet. *(sessions)*
- No backfill. The reminder covers only sessions that end after release.
- Acceptance: a club with sessions that ended before release shows no reminders for them.

**U312 Phone, keyboard, and screen reader.** As a player, I want the issue page, archive, and print to work on my phone, by keyboard, and with a screen reader. *(sessions, site-wide)*
- Cards stack on a phone with no sideways scroll. Tab order is logical. Headings and lists are announced.
- Acceptance: the issue page, archive, and print layout work at phone width; tab order is logical; screen reader announces headings and lists.

### How the rules meet existing behaviour

| Rule | Existing behaviour | Decision |
| --- | --- | --- |
| Two issues per session | Sessions exist with recap, RSVP, quests, shops | New `NewsletterIssue` model links session + kind (pre/post) |
| GM = any game master or club admin | Sessions have no GM field; permissions are separate | All GMs and admins share the issue; all get the reminder |
| Draft on first open | Wrap-up creates no drafts | Draft created when a GM first opens the issue |
| Recap shared with wrap-up | `PlaySession.recap` exists, used in wrap-up (Round 31/33) | One field, edited in either place |
| Suggested deaths by session day | `CharacterStatusChange` kind `died` with `date`; `died_on` on Character | Match by session's local day, as wrap-up matches loot by session day |
| Suggested awards: rare or better items | `LedgerEntry` kind `award` with date (no session link); `Item.rarity` | Match by session day; filter rarity rare, very_rare, legendary |
| Keep/drop, add custom lines | No prior equivalent | Suggestions refresh until publish; frozen copy after |
| Pre issue: date, RSVPs, quests, shops | `PlaySession` fields, `PlayerRSVP`, `Quest.start_date`, `Rotation.close_date` | Queries as described in stories |
| Preview matches page and print | Character sheet and item cards have print views (U35, U38) | Same template, different CSS context |
| Publish freezes content | No prior equivalent | Copy chosen items into issue on publish |
| Correct without re-email | Mail system has `NoticeSent` dedupe | Save updates frozen copy; no new `EmailMessage` |
| Members only, masthead | Club-scoped views standard | Refuse non-members; show club, issue, session, date |
| Archive with filter and pagination | Other club lists use page size 50; the archive picks its own size of 12 | Newest first; filter pre/post; page of 12; side menu only |
| Print layout | Character sheet print (U35) and item cards (U38) | No menus/buttons; block page breaks; black on white |
| Email at publish, optional | Mail system has queue, kinds, suppression, unsubscribe | Kind `newsletter`; tick at publish default off; gated by toggle |
| Newsletter email preference | `EmailPreference` has reminder, notice | Add `newsletter` kind; default on |
| Dashboard reminder 2 days after | Wrap-up shows last ended session within 14 days | Reminder from day 2 until publish or 14 days |
| Reminder email once, deduped | `NoticeSent` used for session reminders | Kind `newsletter_reminder`; key includes session id; skipped if post issue published |
| Toggle hides all | Nine toggles exist (Round 45) | Newsletter toggle gates pages, archive, links, reminder, mail |
| No backfill, release only forward | Pets (Round 49) and graveyard follow this | Reminders only for sessions ending after release |

### What this changes
- `docs/USER_STORIES.md`: adds Round 50, stories U290 to U312.
- `docs/DATA_MODEL.md`: under play_sessions adds **Newsletter issue** (proposed, Round 50): session, kind (pre/post), status, published_at/by, frozen content, kept/dropped suggestion flags. Under mail adds kind `newsletter`, a newsletter email preference, and a reminder dedupe kind.

### Out of scope
1. Code, templates, migrations; the build story.
2. Public link outside the club (for non-members).
3. Death window beyond the session day (manual add only).
4. Awards other than items (coins, points, pets).
5. MCP tools for issues.
6. Pictures in the newsletter.

### Open questions
1. **Public link outside the club (for non-members)?** Proposal: no.
2. **Death window: session day only, or until the next session?** Proposal: session day, plus a manual add.
3. **Awards other than items (coins, points, pets)?** Proposal: items only.
4. **Should RSVP names show, or counts only?** Proposal: names, as the Answers card does.
5. **Should the wrap-up checklist get a "Newsletter published" row?** Proposal: yes, a fourth counted row only when the newsletter is on. Changes `wrapup_status` total from 3.
6. **A reminder to players when a pre issue is published?** Proposal: none beyond the optional email.
7. **Should a GM-only note (`gm_notes`) ever appear?** Proposal: never.
8. **Pre issue reminder if not published?** Proposal: none.
9. **Reminder after 14 days: stop, or keep?** Proposal: stop at 14 days.
10. **Email recipients: all members or only those with RSVP not "no"?** Proposal: all members who have not opted out.
11. **MCP tools for issues.** Proposal: later round.
12. **Do GMs who turned off reminder emails still get the 2-day newsletter reminder?** Proposal: yes, it is a duty notice like the existing notice kind.

### Decisions made without the owner
1. Round 50, U290 to U312.
2. "The GM" = any game master or club admin (sessions have no GM field). All of them get the reminder.
3. Drafts are made on first open. No job creates drafts.
4. Suggestions match by the session's local day, as wrap-up's loot check does. The ledger has no session link.
5. "Rare or better" = rare, very rare, legendary item awards.
6. Suggestions refresh until publish. After publish the issue is a frozen copy.
7. Members only. No public link.
8. Email is a tick at publish, default off, sent once. Corrections never re-send.
9. Reminder: dashboard and email at 2 days after the end; email once and only if the post issue is not published; dashboard until published or 14 days (wrap-up window).
10. No backfill of old sessions. No reminders for sessions that ended before release.
11. Archive and issues go in the side menu; the top bar does not change.
12. No MCP tools and no pictures.

