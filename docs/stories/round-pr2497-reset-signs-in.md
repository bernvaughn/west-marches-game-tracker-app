## Round pr2497: The reset link signs the person in (2027-01-01)

A person who reset a password from an emailed link had to sign in again.

**U249701 Resetting a password from an email signs me in.** As a member, I want "Reset password and sign in" to sign me in and take me to my club, so that I do not sign in a second time. *(mail)*
- After the password is saved I am signed in and land on my club, or on the usual page.
- My other sessions end, this browser is marked as a known device, and the link works once.
- A deactivated account is not signed in.

**U249702 Two-factor stays in force after a reset.** As a site admin, I want the two-factor step to stay in force, so that the reset link cannot skip it. *(mail)*
- The next page after the reset is the two-factor set-up or check.
