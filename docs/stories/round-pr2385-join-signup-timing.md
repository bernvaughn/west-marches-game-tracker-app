## Round PR2385: Invite sign-up timing

**U2385 Keep account status private during invite sign-up.** As a player, I want my account to stay private when someone enters my email on a shared invite page. *(accounts)*
- Sign-up hashes the password twice for both new and taken email addresses.
- If another sign-up takes the address during the insert, the two attempts each hash the password twice.
- Everyone sees the same check-email page. New accounts get a confirmation link. Existing accounts get the usual notice.
