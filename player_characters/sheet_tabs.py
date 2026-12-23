"""Tab order and section placement for the character sheet."""

from collections.abc import Iterable
from dataclasses import dataclass

from django.http import HttpRequest
from django.urls import reverse

from core.redirects import safe_next_url

TOP = "top"
OVERVIEW = "overview"


@dataclass(frozen=True)
class SheetTab:
    key: str
    label: str
    always: bool = True


TABS = (
    SheetTab(OVERVIEW, "Overview"),
    SheetTab("abilities", "Abilities"),
    SheetTab("features", "Features"),
    SheetTab("spells", "Spells", always=False),
    SheetTab("inventory", "Inventory"),
    SheetTab("journal", "Journal"),
)

SECTION_TABS = {
    "play": OVERVIEW,
    "pets": OVERVIEW,
    "numbers": "abilities",
    "armor_class": "abilities",
    "hit_points": "abilities",
    "spells": "spells",
    "attendance_history": "journal",
    "achievements": "journal",
    "player_notices": TOP,
}


def tab_for_section(key: str) -> str:
    return SECTION_TABS.get(key, OVERVIEW)


def requested_tab(request: HttpRequest) -> str:
    """Return the `tab` query value when it names a tab, else the Overview key."""
    key = request.GET.get("tab")
    return key if key in {tab.key for tab in TABS} else OVERVIEW


def section_needed(key: str, open_tab: str, *, panel: bool = False) -> bool:
    """Tell whether a section must be built to render `open_tab`.

    A full page also builds the top notices and the sections of a tab that shows
    only when filled (Spells), so that the tab strip knows what to show. A panel
    reply has no strip and builds only the open tab.
    """
    tab = tab_for_section(key)
    if tab == open_tab:
        return True
    if panel:
        return False
    return tab == TOP or any(t.key == tab and not t.always for t in TABS)


def sheet_tab_list(
    request: HttpRequest, section_keys: Iterable[str]
) -> list[dict[str, str | bool]]:
    populated = {tab_for_section(key) for key in section_keys}
    visible = [tab for tab in TABS if tab.always or tab.key in populated]
    active = request.GET.get("tab")
    if active not in {tab.key for tab in visible}:
        active = OVERVIEW

    return [
        {
            "key": tab.key,
            "label": tab.label,
            "url": request.path if tab.key == OVERVIEW else f"{request.path}?tab={tab.key}",
            "active": tab.key == active,
        }
        for tab in visible
    ]


def sheet_return_url(request: HttpRequest, character, tab: str = "inventory") -> str:
    """Return a safe `next` from the request, else the character sheet on `tab`."""
    for source in (request.POST, request.GET):
        target = safe_next_url(request, source.get("next"))
        if target:
            return target
    url = reverse(
        "characters:detail", kwargs={"club_slug": character.club.slug, "pk": character.pk}
    )
    return f"{url}?tab={tab}"
