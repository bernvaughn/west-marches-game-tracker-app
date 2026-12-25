## Round 270: The Invites page tells the truth about the welcome email (2026-12-25)

The Invites page said "Welcome email sent" when the email only waited in the queue.

**U1353 The Invites page says what happened to the sign-in link.** As a club admin, I want the page to say "Sign-in link queued" and to give the real reason when a send is refused, so that I know what to tell the person. *(accounts)*
- After an invite with the link ticked, the page says "Sign-in link queued for the address".
- A refused send names the real reason, with no doubled period.

**U1354 The Invites table marks a failed welcome email.** As a club admin, I want a failed or bounced welcome email marked in the table with a way to show the link, so that I see who got nothing. *(accounts)*
- The row says "Email failed" and keeps Resend and Remove.
- The row offers "Show a sign-in link" for a person who has not set a password.
- A later sent email clears the mark.
