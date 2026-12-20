## Round 144: Django modernisation (2026-12-20)

**U799 Email sends through Django tasks.** As a club admin, I want each email to send soon after the action without a hand-made thread, so that sends are reliable and tests stay quiet. *(mail)*
- An email queued in a request is sent after commit through `django.tasks`.
- Tests start no mail thread.
- The mail worker still retries queued rows.

**U800 Security headers use Django's built-in CSP.** As a club admin, I want the same Content-Security-Policy header from Django's own middleware, so that we drop a third-party package. *(config)*
- The policy text is unchanged.
- The per-page additions for design, initiative and OAuth consent still apply.

**U801 No deprecated Django APIs at start-up.** As a maintainer, I want a test that fails when settings or app import raises a Django deprecation warning, so that deprecations cannot hide. *(config)*
- `manage.py check` and the WSGI import run with deprecations as errors.
- Admin and header code use the current Django idioms.
