"""Tab order and box placement for the play copy."""

from dataclasses import dataclass

from django.http import HttpRequest

TRACK = "track"
SPELLS = "spells"
SPELL_GROUPS = frozenset({"spell_slots", "pact"})


@dataclass(frozen=True)
class CopyTab:
    key: str
    label: str
    always: bool = True


TABS = (
    CopyTab(TRACK, "Track"),
    CopyTab("stats", "Stats"),
    CopyTab(SPELLS, "Spells", always=False),
    CopyTab("features", "Features"),
    CopyTab("items", "Items"),
    CopyTab("notes", "Notes"),
)


def tab_for_box(box) -> str:
    return SPELLS if box.group in SPELL_GROUPS else TRACK


def tab_query(key: str) -> str:
    """The query string that opens a tab. Track is the default and has none."""
    return "" if key == TRACK else f"?tab={key}"


def tab_list(request: HttpRequest, show_spells: bool) -> list[dict[str, str | bool]]:
    visible = [tab for tab in TABS if tab.always or show_spells]
    active = request.GET.get("tab")
    if active not in {tab.key for tab in visible}:
        active = TRACK
    return [
        {
            "key": tab.key,
            "label": tab.label,
            "url": f"{request.path}{tab_query(tab.key)}",
            "active": tab.key == active,
        }
        for tab in visible
    ]
