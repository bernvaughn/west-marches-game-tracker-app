# User Stories

The stories live in `docs/stories/`, one file per round. Find a story id with `uv run python -m core.stories` or `git grep`. The index it writes is not kept in git.

To add a story, put it in a new or current round file in `docs/stories/`. Open the pull request first. A draft is fine. The new id is `U<PR number>`, for example `U2318`. For more than one story use `U<PR number>01`, `U<PR number>02`. A new round file is `round-pr<PR number>-<slug>.md`, with the heading `## PR <number>: <title> (<date>)`. Never commit `INDEX.md`.
