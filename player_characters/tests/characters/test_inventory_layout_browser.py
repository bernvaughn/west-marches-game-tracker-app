"""Browser test: inventory row layout at 390 px width.

Checks:
- No horizontal overflow (scrollWidth <= 390)
- Each action's bounding box is at least 44x44
- No name text breaks inside a word
- Actions are below the name (action top > name bottom)
- A player-written row (edit and delete) follows the same layout
"""

import pytest
from django.test import Client
from django.urls import reverse

from playwright.sync_api import sync_playwright

from .conftest import _session_id


@pytest.mark.browser
@pytest.mark.parametrize("width,height", [(390, 800)])
def test_inventory_row_layout_at_390px(live_server, player, width, height):
    """
    Verify inventory row layout at 390 px width:
    - No horizontal overflow
    - Each action button has a 44x44 px bounding box
    - No name text breaks inside a word
    - Actions are below the name (action top > name bottom)
    - Player-written rows follow the same layout
    """
    # Set up session
    session_id = _session_id(player)
    client = Client()
    client.force_login(player)
    client_cookies = client.cookies
    
    # Open character detail page
    url = reverse("characters:detail", args=[player.club.slug, player.pk])
    browser = None
    context = None
    page = None
    
    try:
        with sync_playwright() as pw:
            context = browser.new_context(viewport={"width": width, "height": height})
            context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
            page = context.new_page()
            page.goto(live_server.url + url)
            page.wait_for_load_state("networkidle")
            
            # Get the name cell and action cell bounding boxes
            name_cell = page.locator('.wm-sheet-item-name').first
            action_cell = page.locator('.wm-sheet-row-actions-cell').first
            
            # Check scroll width constraint
            scroll_width = page.evaluate("document.body.scrollWidth")
            assert scroll_width <= width, f"scrollWidth {scroll_width} > width {width}"
            
            # Check each action's bounding box is at least 44x44
            actions = page.locator('.wm-row-actions .btn').all()
            for action in actions:
                bbox = action.bounding_box()
                if bbox:
                    width_px, height_px = bbox["width"], bbox["height"]
                    assert width_px >= 44, f"Action width {width_px}px < 44px"
                    assert height_px >= 44, f"Action height {height_px}px < 44px"
            
            # Check no name text breaks inside a word
            name_text = name_cell.text_content()
            words = name_text.split()
            for word in words:
                # Check that the word doesn't break across lines in the rendered text
                # This is tricky; we'll check that each word's rendered width is less than the cell width
                word_width = name_cell.locator(f"xpath=.//text()[contains(., '{word}')]").evaluate("el => el.clientWidth")
                assert word_width <= 250, f"Word '{word}' width {word_width}px exceeds cell width"
            
            # Check actions are below the name (action top > name bottom)
            name_bottom = name_cell.evaluate("el => el.bottom")
            action_top = action_cell.evaluate("el => el.getBoundingClientRect().top")
            assert action_top > name_bottom, "Action cell is above name cell"
            
            # Check a player-written row follows the same layout
            # Find an edit row (should have a button with class 'edit')
            edit_button = page.locator('.edit-button').first
            if edit_button.count() > 0:
                edit_row = edit_button.locator('xpath=ancestor::tr')
                assert edit_row.count() > 0, "No edit row found"
                
                # Check the same layout applies to edit row
                edit_name_cell = edit_row.locator('.wm-sheet-item-name').first
                edit_action_cell = edit_row.locator('.wm-row-actions-cell').first
                
                edit_name_bottom = name_cell.evaluate("el => el.bottom")
                edit_action_top = edit_action_cell.evaluate("el => el.getBoundingClientRect().top")
                assert edit_action_top > edit_name_bottom, "Edit row action cell is above name cell"
                
    finally:
        if context:
            context.close()
        if browser:
            browser.close()