"""Tests for phone table fixes on points award page."""

import pytest
from selenium.webdriver.remote.webdriver import WebDriver

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

from selenium.webdriver.chrome.options import Options

# Import the Selenium driver fixture
from tests.conftest import browser


@pytest.mark.browser
def test_points_award_phone_scroll_width(browser: WebDriver) -> None:
    """
    Test that the points award page table scrolls properly at 390px width.
    """
    # Visit points award page
    browser.get("http://localhost:8000/downtime/points/")
    # Wait for table to be visible
    WebDriverWait(browser, 10).until(
        EC.presence_of_element_located((By.CSS_SELECTOR, ".wm-table-scroll"))
    )
    
    # Get the scroll width and client width
    scroll_elem = browser.find_element(By.CSS_SELECTOR, ".wm-table-scroll")
    scroll_width = scroll_elem.get_attribute("scrollWidth")
    client_width = scroll_elem.get_attribute("clientWidth")
    
    # Convert to integers
    scroll_width_int = int(scroll_width)
    client_width_int = int(client_width)
    
    # Assert that scrollWidth <= clientWidth
    assert scroll_width_int <= client_width_int, (
        f"Points award scroll width {scroll_width_int}px exceeds client width {client_width_int}px"
    )