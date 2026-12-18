from datetime import date

import pytest
from django.urls import reverse

from accounts.models import Membership
from items.models import Item
from items.tests.factories import make_enchantment, make_generated_item
from ledger.services import Line, record
from player_characters.models import Character
from shops.models import Rotation, Shop, ShopDepartment, ShopEnchantment, ShopStock

# Import Playwright fixtures
from playwright.sync_api import sync_playwright


@pytest.fixture
def browser():
    """Playwright browser fixture."""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        yield browser
        browser.close()