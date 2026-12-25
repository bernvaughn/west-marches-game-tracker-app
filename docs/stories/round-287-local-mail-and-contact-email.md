## Round 287: Local mail and the contact email (2026-12-25)

On a local build no email could be read, and a blank contact email cleared the saved one at once.

**U1435 On a local build an email prints to the console and stays readable in the email log.** As a developer with no mail key, I want each email printed and its text kept, so that I can click its link. *(mail)*
- With DEBUG on and no key, the email is marked sent with a "console" note.
- The email log shows its text, and the link is clickable.
- With DEBUG off, a missing key still fails the email.

**U1436 The resend message says the sign-in link is queued.** As a club admin, I want the message to be true, so that I do not think the email already arrived. *(mail)*
- The message reads "New sign-in link queued for <email>."

**U1437 Saving an empty contact email changes nothing and says what to do.** As a club admin, I want a blank save to be refused, so that I do not clear the email by mistake. *(mail)*
- The card says "Enter an email, or use Remove." and keeps the saved email.
- The button reads "Save contact email".

**U1438 Removing the contact email asks for a confirm and shows one message.** As a club admin, I want a separate Remove button with a confirm, so that clearing is deliberate. *(mail)*
- "Remove contact email" asks before it clears.
- One success message shows, also with no JavaScript, where the full settings page returns.
