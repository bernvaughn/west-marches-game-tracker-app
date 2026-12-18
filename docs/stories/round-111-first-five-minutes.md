## Round 112: the first five minutes (2026-12-18)

A new player scans a QR code and lands on the join page. These stories make each step from there to a first character clear.

    **U703** A new player sees what the app is on the join page.** As a new player who follows an invite link, I want to see what the app is and what happens next, so that I trust it and ask to join. *(accounts, core)*
- The join page shows the app name as a wordmark, then the tagline, as on the login page.
- One line says "{APP_NAME} keeps your club's characters, shops and quests in one place."
- Signed out, "Make an account" comes first as the main button. "Sign in" comes second as an outline button.
- Signed out and in the "Ask to join" state, a muted line under the buttons says "A club admin approves requests. You get an email."
- When nobody is signed in, the top bar shows no character chip and no approvals menu.

    **U704** The new account form says Password and Password again.** As a new player, I want plain labels on the account form, so that the form does not look broken. *(accounts)*
- The two password fields are labelled "Password" and "Password again".
- The field names stay password1 and password2, so errors still show on the right field.
- The "Sign in" link under the form has space above it.

    **U705** The guided character shows the true step count.** As a new player, I want the guided character to count its real steps, so that I know how far I am. *(player_characters)*
- The steps read "Step 1 of 2: Name" and "Step 2 of 2: Class and background". The step 2 button says "Create character", next to "Back".
- When the club has an active starting equipment template, step 2 says "Next you see your starting gear."
- A progress bar fills to 1 of 2 and 2 of 2. It uses no inline style.
    **U705** The guided character shows the true step count.** As a new player, I want the guided character to count its real steps, so that I know how far I am. *(player_characters)*
- Each step sits in the standard card. "Use the full form" is a small text link under the card, with a 44 px tap area.

    **U706** An empty rumour, goal or choices page says what comes next.** As a new player, I want an empty page to say what goes there and where to go now, so that I am not stuck. *(play_sessions, goals, character_build)*
- An empty rumour board says "Rumours are short hooks that game masters post between sessions. New ones appear here." Players get "See upcoming sessions". Managers get "Post a rumour".
- An empty club goals page says "Club goals are things the club builds together, such as a new building in Town. A game master or admin starts one, and it appears here." Players get "Go to Town". Managers keep "New goal".
- An empty character choices page says "Choices appear here when a level gives your character a pick, such as a subclass or a feat." A "Back to sheet" button goes to the character sheet.
- Each page uses the shared empty state panel and reads well in light and dark.

    **U707** An empty rumour, goal or choices page says what comes next.** As a new player, I want an empty page to say what goes there and where to go now, so that I am not stuck. *(play_sessions, goals, character_build)*
- Below 576 px the landing page shows phone shots of the town, the quest board and the character sheet.
- The phone shots are 390 px wide at device scale 2, in the light theme, and each is under 200 KB.
- The phone and desktop pictures share the same alt text. The page does not jump while they load.
- The screenshot script makes the phone shots too.
