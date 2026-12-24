## Round 275: Password forms mark the rule that failed (2026-12-24)

A person typed a weak password and saw one long error. They could not tell which rule failed. A person with a temporary password also had to type it again.

**U1375 After a failed try, a password form marks each rule that failed.** As a person who sets a password, I want to see which rules I missed, so that I can fix them in one try. *(accounts)*
- The welcome page, the email reset page, the password change page and the join sign-up page show one line per rule.
- A failed rule shows a cross and the words "Not met". The words carry the meaning, not the color.
- A rule that passed shows "Met". Before any try, the lines show the rule text only.

**U1376 A person with a temporary password sets a new one without the old one.** As a person who signed in with a temporary password, I want to skip the "Old password" field, so that I do not type a password I did not choose. *(accounts)*
- The forced change form has no "Old password" field.
- A normal password change still asks for the old password.
- Agent connections are still revoked when the box is ticked, and the password history is still saved.
