## Round 63: plans, owners and club lifecycle (2026-12-15)

**U375 Clubs have an owner and accounts have a plan.** As a site admin, I want every club to have an owner and every account a plan, so limits can follow the owner. *(accounts)*
- `User.plan` is free, plus, max or unlimited. It defaults to free.
- The migration makes the lowest-pk active superuser the Unlimited owner of every club that is not a demo sandbox.

**U376 The site admin sets an account's plan.** As a site admin, I want to set an account's plan, so I can move a person up or down without billing. *(accounts)*
- Only a site admin sets a plan. A downgrade trims nothing.

**U377 A club shows its owner's plan.** As a club member, I want to see the plan my club runs on, so I know its limits. *(accounts)*
- The club shows its owner and the owner's plan.

**U378 An owner cannot own more clubs than the plan allows.** As a site admin, I want an owner kept to the plan's club count, so abuse stays bounded. *(accounts)*
- Free 1 club, Plus 3, Max 10, Unlimited no limit.
- Sandbox clubs never count. Archived clubs do.

**U379 A club cannot grow past its plan's limits.** As a site admin, I want a club kept inside its owner's plan, so one club cannot use unbounded space. *(accounts)*
- Players, characters, items and town entries are limited. Adding is allowed while used plus new is at most the limit.
- The message is one sentence and links to the plans page.

**U380 An over-limit club keeps working but cannot grow.** As a club member, I want an over-limit club to keep working, so a downgrade never breaks play. *(accounts)*
- Only adds of the full resource fail. Nothing is deleted.

**U381 Agent proposals respect the plan's limits.** As a club admin, I want agent proposals to stop at the plan's limits, so an agent cannot grow a club past them. *(agent_access)*
- An agent gets the same sentence as a tool error.

**U382 Quests, map, pets and newsletter need Plus.** As a club admin, I want the Plus features gated by plan, so Free clubs stay simple. *(accounts)*
- A locked switch keeps its stored value, so an upgrade restores it.

**U383 Adventures and agent access need Plus.** As a club admin, I want adventures and agent access gated by plan. *(accounts)*
- Free clubs see a needs-Plus message.

**U384 The plans page shows Free, Plus and Max.** As a visitor, I want a plans page with the three plans, so I can compare them. *(accounts)*
- Prices and limits are marked tentative.

**U385 The owner archives and restores a club.** As a club owner, I want to archive and restore my club, so I can pause it safely. *(accounts)*
- Only the owner or a site admin archives or restores.

**U386 Members see that a club is archived and when it will be deleted.** As a club member, I want an archived club to say when it will be deleted. *(accounts)*
- The archived page returns HTTP 410 and names the delete date.

**U387 Archived clubs are deleted after 30 days.** As a site admin, I want archived clubs purged after 30 days, so storage is reclaimed. *(accounts)*
- The purge is a dry run unless applied. It never deletes a user account.

**U388 The owner offers a club to another owner, who accepts within 7 days.** As a club owner, I want to hand my club to another account, so it can live on. *(accounts)*
- The receiver must be on Plus or above and have room for one more club.
- One pending offer per club. An offer expires after 7 days.

**U389 Both owners get transfer notices, and transfers are logged.** As a club owner, I want an email and a log entry for a transfer, so nothing happens unseen. *(accounts)*
- Email goes to both owners on accept or decline.

**U390 Demo sandbox clubs have no limits.** As a demo visitor, I want my sandbox club free of limits, so the demo shows every feature. *(sandbox)*
- Sandbox clubs, ownerless clubs and DEMO_MODE are Unlimited and never counted.

