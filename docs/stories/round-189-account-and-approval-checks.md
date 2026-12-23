## Round 189: account and approval checks (2026-12-23)

Offers, emailed links, sign-in and approvals check the account and the content first.

**U950 An offer to join needs a confirmed email.** As a club admin, I want an offer to go only to a person with a confirmed email, so that a role in my club reaches the right person. *(accounts)*
- Adding a person with an unconfirmed email shows: "That person has not confirmed their email yet. Ask them to open the link in the confirmation email, then add them again."
- Accepting an offer before the email is confirmed shows "Confirm your email first. Open the link in the confirmation email." The offer stays pending.
- The cleanup of unconfirmed accounts still deletes such an account.

**U951 The join confirmation link asks for a button press.** As a new player, I want the confirmation link to show a "Confirm my email" button, so that only my own press confirms my email. *(accounts)*
- Opening the link changes nothing and shows the button.
- Pressing the button confirms the email and shows the result page.
- A used or expired link shows "link no longer works" on open and on press.

**U952 A new password ends pending emailed links.** As a player, I want a new password to end my pending email change and password reset links, so that an old email cannot change my account. *(mail)*
- Setting a password ends welcome, email change and password reset links.
- Confirming an email change ends pending password reset links.

**U953 An email change signs out every device.** As a player, I want a confirmed email change to sign out every device, so that only I stay in control of my account. *(mail)*
- After the change, every session of the person ends, the current one too.
- Forgot password still ends the other sessions as before.

**U954 Approve refuses a proposal that changed since it was shown.** As a club admin, I want approve to refuse a proposal that changed after I opened it, so that I apply only the content I checked. *(agent_access)*
- Every approve form sends the revision it showed.
- A changed or missing revision shows "This proposal changed after you opened it. Check the new content, then approve again." with the new content. Typed edits are dropped.
- Bundle approve checks the bundle revision. Child approve checks the child revision.
- Bulk approve skips a changed row, reports "Changed since you opened the list", and approves the other rows.
- The review inbox approve also checks the revision.

**U955 A person without a display name shows as "Member".** As a player, I want a person with no display name to show as "Member", so that other players never see an email address. *(accounts)*
- A person's label is the display name, else "Member".
- A player page never shows another person's email.
- A person still sees their own email. Club admins still see emails. A GM who is not an admin sees an email only where the club allows it.

**U956 Staff accounts need the second sign-in step.** As a site owner, I want staff accounts to use the second sign-in step, so that staff access is as safe as superuser access. *(accounts)*
- The second step applies to staff and to superusers.

**U957 Award lines have a maximum.** As a club admin, I want an agent award line with too large coins or quantity refused, so that a proposal holds only amounts the app can store. *(agent_access)*
- `coins_cp` or `quantity` above 2147483647 is refused with a clear message.
- Zero and negative values are refused as before.

**U958 A dead agent token writes no use row.** As a club admin, I want a revoked, inactive or expired agent token to log no use, so that the token log shows only real uses. *(agent_access)*
- A revoked or inactive token is refused and writes no USE row.
- An expired token writes its EXPIRE row and no USE row.
- A live token writes a USE row as before.

**U959 Sign-up and forgot password give the same reply for any address.** As a player, I want sign-up and forgot password to reply the same for any address, so that nobody learns from the page if I have an account. *(accounts)*
- Sign-up signs nobody in. Each address goes to the same "Check your email" page with a sign-in link.
- The owner of an existing account gets an email that says to sign in or reset the password.
- Forgot password shows the neutral reply for every address, and adds: "No email after a few minutes? Ask a club admin for a temporary password."
- The "email is off" message shows only when email is off for the whole site or in demo mode.

**U960 A known device can still sign in during a lockout.** As a player, I want my own device to still sign me in while too many wrong tries block my email, so that other people's tries do not lock me out. *(accounts)*
- A successful sign-in marks the device as known for that account for 180 days.
- During a lockout, a known device may try 5 times in 15 minutes. Other devices get the same refusal as today.
- A password change ends the known-device mark.
