## Round 285: Common time zones first (2026-12-25)

The club time zone list showed 486 raw names, including `Factory` and `localtime`.

**U1425 The time zone list starts with common zones.** As a club admin, I want about 30 common zones with friendly names at the top of the time zone select, so that I find mine fast. *(accounts)*
- The select has a "Common" group, then an "All time zones" group.
- A zone shows in one group only.

**U1426 The time zone list has no odd names.** As a club admin, I want the list to hide `Factory`, `localtime` and bare aliases, so that I only see real places. *(accounts)*
- A name with no "/" is not offered, except UTC.
- A post of `Factory` is refused.

**U1427 A saved zone that is not listed stays valid.** As a club admin, I want a club with a saved zone such as GMT to keep it, so that I can still save the settings. *(accounts)*
- The saved zone shows selected in "All time zones".
- Save and Save all both accept it.
