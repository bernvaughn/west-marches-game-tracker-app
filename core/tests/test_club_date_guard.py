"""Keep new club dates on play_sessions.core.club_today or club_day."""

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DATE_USE = re.compile(r"\b(?:timezone\.localdate\b|date\.today\(\)|timezone\.now\(\)\.date\(\))")

# Remove entries as each area switches to club dates. Never raise a count.
PENDING = {
    "accounts/context_processors.py": 1,
    "accounts/dashboard_providers.py": 1,
    "accounts/dashboard_ready.py": 4,
    "accounts/features_open_work.py": 2,
    "accounts/forms/grants.py": 1,
    "accounts/join_sheet.py": 1,
    "accounts/search.py": 2,
    "accounts/views/club_export.py": 1,
    "accounts/views/dashboard_downtime.py": 1,
    "accounts/views/dashboard_quests.py": 1,
    "accounts/views/dashboard_quick_actions.py": 2,
    "accounts/views/invite_links.py": 1,
    "agent_access/change_kinds/downtime_action.py": 1,
    "agent_access/change_kinds/downtime_action_retire.py": 1,
    "agent_access/change_kinds/goal.py": 2,
    "agent_access/change_kinds/quest.py": 1,
    "agent_access/change_kinds/quest_create.py": 1,
    "agent_access/change_kinds/quest_retire.py": 1,
    "agent_access/change_kinds/quest_update.py": 1,
    "agent_access/change_kinds/rotation_retire.py": 1,
    "agent_access/mcp/tools_batches.py": 1,
    "agent_access/mcp/tools_downtime.py": 1,
    "agent_access/mcp/tools_lookup.py": 3,
    "agent_access/mcp/tools_rotations.py": 1,
    "downtime/forms.py": 1,
    "downtime/hooks_dashboard.py": 1,
    "downtime/saving.py": 1,
    "downtime/services.py": 3,
    "downtime/views/actions.py": 1,
    "downtime/views/adventure.py": 1,
    "downtime/views/agenda.py": 3,
    "downtime/views/play.py": 3,
    "goals/giving.py": 1,
    "goals/views/rewards.py": 3,
    "items/views/sheet_export.py": 1,
    "items/views/views.py": 3,
    "ledger/economy.py": 2,
    "ledger/services.py": 2,
    "ledger/views.py": 1,
    "ledger/views_economy.py": 1,
    "ledger/views_export.py": 1,
    "map/forms.py": 1,
    "map/forms_credit.py": 1,
    "map/forms_requests.py": 1,
    "map/services.py": 3,
    "play_sessions/calendar.py": 3,
    "play_sessions/hooks_wrapup.py": 1,
    "play_sessions/wrapup.py": 1,
    "play_tracker/views_table_sheet.py": 1,
    "play_tracker/views_table_sheets.py": 1,
    "player_characters/character_death_forms.py": 3,
    "player_characters/forms_adjust.py": 2,
    "player_characters/life.py": 5,
    "player_characters/views/character_print.py": 5,
    "player_characters/views/characters_csv.py": 1,
    "player_items/resolve.py": 1,
    "rewards/grant.py": 1,
    "shops/buying.py": 1,
    "shops/disenchant.py": 1,
    "shops/enchant.py": 1,
    "shops/seeding.py": 1,
    "shops/selling.py": 1,
    "shops/services/_core.py": 4,
    "shops/templatetags/shop_tags.py": 1,
    "shops/views/browse.py": 3,
    "shops/views/buy.py": 1,
    "shops/views/disenchant.py": 1,
    "shops/views/enchant.py": 1,
    "shops/views/manage.py": 2,
    "shops/views/rotations.py": 1,
    "shops/views/sell.py": 2,
    "shops/views/sell_junk.py": 2,
    "wishlist/providers.py": 1,
}


def date_uses(source):
    hits = []
    for number, line in enumerate(source.splitlines(), 1):
        code, _, comment = line.partition("#")
        if re.match(r"\s*not a club date:\s*\S", comment):
            continue
        # Model defaults are fallbacks. Creators supply the club date.
        code = code.replace("models.DateField(default=timezone.localdate)", "")
        hits.extend(number for _ in DATE_USE.finditer(code))
    return hits


@pytest.mark.story("U2498")
def test_guard_requires_a_reason():
    assert date_uses("today = timezone.localdate()") == [1]
    assert date_uses("day = timezone.localdate(created)") == [1]
    assert date_uses("today = date.today()") == [1]
    assert date_uses("day = timezone.now().date()") == [1]
    assert date_uses("day = timezone.localdate()  # not a club date: ") == [1]
    assert not date_uses("year = timezone.localdate().year  # not a club date: site copyright")
    assert not date_uses("day = models.DateField(default=timezone.localdate)")


@pytest.mark.story("U2498")
def test_club_dates_use_shared_helpers():
    paths = subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "*.py"],
        cwd=ROOT,
        text=True,
    )
    actual = {}
    for name in paths.splitlines():
        path = Path(name)
        if {"tests", "migrations", "scripts"}.intersection(path.parts):
            continue
        if path.name.startswith("test_") or path.name == "demo.py":
            continue
        hits = date_uses((ROOT / path).read_text(encoding="utf-8"))
        if hits:
            actual[name] = len(hits)
    assert actual == PENDING, "Use club_today/club_day, explain a non-club date, or lower PENDING"
