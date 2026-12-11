"""Tests for item details icon on downtime screens (U186)."""

import os
import re

import pytest
from django.urls import reverse

from downtime.models import DowntimeEntryItem

pytestmark = [pytest.mark.story("U186"), pytest.mark.django_db]


def _scan_templates_for_missing_info_true(template_dir):
    """Scan templates in template_dir for _item_name.html includes without info=True.

    Returns a list of (file_path, line_number, line_content) for each violation.
    """
    violations = []
    # Match any {% include "items/_item_name.html" ... %} tag, including dotted
    # item names like ei.item, rw.item, r.item, row.item, reward.item.
    pattern = re.compile(r'{%\s*include\s+["\']items/_item_name\.html["\'][^%]*%}')

    found_any = False
    for root, _, files in os.walk(template_dir):
        for file in files:
            if file.endswith(".html"):
                file_path = os.path.join(root, file)
                with open(file_path) as f:
                    for i, line in enumerate(f, 1):
                        match = pattern.search(line)
                        if match:
                            found_any = True
                            if "info=True" not in match.group(0):
                                violations.append((file_path, i, line.strip()))
    assert found_any, f"No _item_name.html includes found in {template_dir}"
    return violations


def test_play_page_shows_item_details_icon_for_rewards(
    login, club, player, character, action, entries, item
):
    """Play page shows 'i' icon with aria-label, class, and correct URLs for reward items."""
    # Give the action entries some items so they appear in rewards
    entry = entries[0]
    DowntimeEntryItem.objects.create(entry=entry, item=item, quantity=2)

    body = login(player).get(reverse("downtime:play", args=[club.slug])).content.decode()

    # Check for the icon with correct attributes
    assert f'aria-label="Details for {item.name}"' in body
    assert "wm-item-info" in body
    assert "no-print" in body
    assert f'href="{reverse("items:detail", args=[club.slug, item.pk])}"' in body
    assert f'hx-get="{reverse("items:details_modal", args=[club.slug, item.pk])}"' in body
    assert "data-app-modal" in body


def test_icon_outside_take_job_form(login, club, player, character, action, entries, item):
    """Icon sits outside the 'Take the job' form - form contains no wm-item-info."""
    entry = entries[0]
    DowntimeEntryItem.objects.create(entry=entry, item=item, quantity=2)

    body = login(player).get(reverse("downtime:play", args=[club.slug])).content.decode()

    # Find each form and verify it doesn't contain wm-item-info
    form_starts = [m.start() for m in re.finditer(r"<form\b", body)]
    for start in form_starts:
        # Find the end of this form
        end = body.find("</form>", start)
        if end == -1:
            continue
        form_html = body[start : end + 7]
        assert "wm-item-info" not in form_html, f"Form contains wm-item-info: {form_html[:200]}"


def test_guard_no_item_name_include_without_info_true():
    """Guard test: no _item_name.html include in downtime/templates lacks info=True."""
    template_dir = os.path.join(os.path.dirname(__file__), "..", "templates", "downtime")
    violations = _scan_templates_for_missing_info_true(template_dir)

    # Exception list - start empty, justify any entry here
    # Format: {"path/to/template.html:line": "justification"}
    EXCEPTIONS = {}

    unexpected = []
    for file_path, line_num, line in violations:
        rel_path = os.path.relpath(file_path, template_dir)
        key = f"{rel_path}:{line_num}"
        if key not in EXCEPTIONS:
            unexpected.append(f"{key}: {line}")

    assert not unexpected, (
        "Found _item_name.html includes without info=True in downtime templates:\n"
        + "\n".join(unexpected)
        + "\n\nAdd to EXCEPTIONS dict with justification if intentional."
    )


@pytest.mark.story("U186")
def test_print_page_excludes_icon(downtime_play_page_body):
    """The icon has no-print class so it should not appear in print output.

    We verify the class is present; actual print CSS is not tested here.
    """
    # This is a placeholder - the no-print class is verified in the play page test
    # Actual print rendering is tested in quests test suite
    assert "no-print" in downtime_play_page_body


# Re-use the play page body fixture from test_d8_d9_d10
@pytest.fixture
def downtime_play_page_body(login, club, player, character, action, entries, item):
    entry = entries[0]
    DowntimeEntryItem.objects.create(entry=entry, item=item, quantity=2)
    return login(player).get(reverse("downtime:play", args=[club.slug])).content.decode()
