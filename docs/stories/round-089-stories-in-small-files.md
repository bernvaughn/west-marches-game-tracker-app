## Round 89: stories in small files (2026-12-16)

**U530 Find a story without reading them all.** As a developer or agent, I want the user stories in small files, so that I can find a story without reading all of them. *(docs)*

- Each round has its own file in `docs/stories/`. The text of the stories is unchanged.
- `docs/stories/INDEX.md` lists each id, title and file. It names the next free ids and the next round.
- Run `uv run python -m core.stories` to rebuild the index.
- A test fails when a new story id is used twice, when the index is stale, or when a test uses an id the index lacks.
