## Round PR 2403: play copy on a phone, tracking first

**U2403 Hit points first on a phone play copy.** As a player tracking my character on a phone, I want hit points and the things I tap to be the first thing I see, so that I do not scroll past reference numbers. *(play_tracker)*
- On a phone the reference block is one summary button such as "AC 15 · Init +4 · Speed 30 ft.", closed at the start.
- The button has aria-expanded and aria-controls, and each play copy remembers its choice on the device.
- At 375 by 800 the Hit points box, the tabs and the last-action line show without scrolling.
- On a wide screen and in print nothing changes. The Consume link has a tap area of at least 44 px.
