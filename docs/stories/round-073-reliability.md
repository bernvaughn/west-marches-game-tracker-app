## Round 73: reliability (2026-12-16)

**U440 A form that moves coins, items or downtime points saves once when it is posted twice.** As a game master or player, I want a form that moves coins, items or downtime points to save once when it is posted twice, so the ledger never pays twice. *(core, player_characters, downtime, accounts)*
- Bulk award, adjust, consume, downtime point awards and inbox grants (single and batch) write once.
- A repeated post writes nothing and says "This was already saved. It was not saved again."
- A failed save does not use up the form, so the person can try again.

**U441 The send button turns off while a form is sending.** As a player or game master, I want the send button to turn off while a form is sending, so a second click does not send it again. *(core)*
- The button that was clicked still sends its value.
- The form works again after the Back button or a finished htmx request.

**U442 Session reminders still go out when the mail run is late.** As a player, I want my session reminder to arrive when the mail run is late, so I do not miss a game. *(mail)*
- A run 30 minutes late still sends each due reminder once. Only the closest due reminder is sent.
- A club with no mail settings uses the default reminder days.
- No reminder goes out for a session that started or was cancelled.

**U443 Each email goes out once and is retried after 1, 5 and 30 minutes.** As a player, I want each email to go out once and be retried when sending fails, so I get it exactly once. *(mail)*
- Two mail runs at the same time send one email.
- A failed send is retried after 1, 5 and 30 minutes, then marked failed.

**U444 Error pages say what went wrong and link home.** As a player or game master, I want error pages that say what went wrong and link home, so I am never stuck on a raw page. *(core)*
- The 400, 403, 404, 500 and expired-form pages use the site's look and have a "Back to home" link.
- The 500 page shows when the database is down.

**U445 A failed action shows a message, and a signed-out person goes to the sign-in page.** As a player or game master, I want a short message when an action fails, and the sign-in page when I am signed out, so I know what to do next. *(core)*
- A failed request shows a message that says what to do next.
- A signed-out person is sent to the sign-in page and comes back to the same page after signing in.

**U446 The owner sees errors in the server log and can turn on error reports and a heartbeat.** As the site owner, I want errors in the server log, and error reports and a mail heartbeat that I can turn on, so I hear about a failure before players do. *(core, mail, deploy)*
- Warnings and errors go to the server log.
- Error reports and the heartbeat are off until a setting turns them on.
- Reports and pings carry no names, email addresses or form contents.

**U447 One mail worker runs all the time and restarts by itself.** As the site owner, I want one mail worker that runs all the time and restarts by itself, so mail keeps going after a crash or a deploy. *(mail, deploy)*
- The worker runs the mail jobs once a minute. A failed run is logged and the next run goes on.
- On stop it finishes the current run. A deploy restarts it with the new code.

**U448 Old sessions, tokens, notices and emails are cleared every day.** As the site owner, I want old sign-in sessions, tokens, notices and emails cleared every day, so the database does not grow forever. *(core, mail, deploy)*
- The job runs daily at 04:15 and catches up after the server was off.
- It keeps form tokens 7 days, and old notices and sent emails 90 days.
- One failed step does not stop the others.

