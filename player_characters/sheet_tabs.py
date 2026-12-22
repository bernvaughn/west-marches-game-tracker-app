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
