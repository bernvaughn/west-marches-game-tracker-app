import re

import pytest

from .test_sheet import sheet, u  # noqa: F401


@pytest.mark.story("U867")
def test_overview_card_order(club, login, player, sheet):  # noqa: F811
    html = login(player).get(u("characters:detail", club, sheet.pk)).content.decode()
    panel = html.split('id="sheet-tab-overview-panel"')[1].split('id="sheet-tab-abilities-panel"')[
        0
    ]
    pos = [panel.index(k) for k in ("sheet-combat", "sheet-coins", "sheet-description")]
    assert pos == sorted(pos)
    if 'data-sheet-section="play"' in panel:
        assert panel.index("sheet-description") < panel.index('data-sheet-section="play"')
    for sid in ("sheet-combat", "sheet-description"):
        m = re.search(rf'<section class="([^"]*)" aria-labelledby="{sid}"', panel)
        assert "wm-sheet-full" in m.group(1)
    dl = panel.split('class="wm-sheet-stats wm-sheet-combat"')[1].split("</dl>")[0]
    assert dl.count('class="wm-sheet-stat') >= 5
