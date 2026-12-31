## Round PR 2440: agent species ranges and background prompts

**U2440 Fill in species ranges and background prompts through the connector.** As a club admin, I can have my connected agent read and propose the usual height and weight of a species and the idea prompts of a background, and I approve them on the review screen. *(agent_access)*
- A species proposal takes both ends of a height or weight range, or neither, and the lowest is not above the highest.
- A background proposal takes at most 5 prompts of 200 characters for each prompt field.
- The review screen shows each change in plain words, such as "Usual height: 5 ft to 6 ft".
- A stale proposal is refused and undo restores the earlier values.
