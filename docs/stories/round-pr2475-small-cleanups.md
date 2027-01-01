## Round PR2475: Small cleanups (2027-01-01)

**U247501 See a short ability score check.** As a new player, I want a short check before I save my scores, so that the new scores and Save stay in view. *(character_build)*

- "Other numbers that change" sits in a closed fold whose label gives the count.
- The new scores, any warning and the Save button stay outside the fold.
- It works the same for a first save and a later change.

**U247502 Know which table I am wrapping up.** As a GM who wraps up several tables in a row, I want each wrap-up page to name its table, so that I do not mix them up. *(play_sessions)*

- When the session has more than one table, the Club table's wrap-up page shows "Table: Club table".
- When the Club table is the only table, no table line shows.

**U247503 See no empty split area.** As a GM, I do not want a heading with nothing under it, so that the form is clear. *(play_sessions)*

- When every shared parcel is added to the split, the area shows "All shared parcels are added."
- "No shared parcels are available." stays for the case where none exist and none are added.
