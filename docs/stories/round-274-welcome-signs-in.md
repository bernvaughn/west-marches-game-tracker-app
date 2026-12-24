## Round 274: The welcome link signs the person in (2026-12-24)

A person who set a password from a welcome email had to sign in again.

**U1370 Setting a password from a welcome email signs me in.** As a new member, I want "Set password and sign in" to sign me in and take me to my club, so that I do not sign in a second time. *(mail)*
- After the password is saved I am signed in and land on the club in the link.
- If the link has no club, or I am not a member of it, I land on the usual page.
- My other sessions end and this browser is marked as a known device.

**U1371 A site admin still meets two-factor after the welcome page.** As a site admin, I want the two-factor step to stay in force, so that the welcome link cannot skip it. *(mail)*
- The next page after the welcome page is the two-factor set-up or check.

**U1372 A deactivated account is not signed in by the welcome page.** As a club admin, I want a deactivated account to stay signed out, so that deactivation holds. *(mail)*
- The password is saved, no sign-in happens, and the person sees a plain message.
- The other sessions of the person end.
