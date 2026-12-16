## Round 62: weekly release in a busy week (2026-12-15)

**U362 Weekly release copes with a busy week.** As the site owner, I want the weekly release to work when many commits piled up, so I do not publish by hand. *(ops)*
- It reads every page of the compare result and takes the head from the tip of `main`.
- It finds merged PRs with one list call, and keeps the feature / enhancement / story-title bump rule.
- A truncated file list is never called "docs only".
- More than 1,000 commits stops with the number and "Release by hand".

