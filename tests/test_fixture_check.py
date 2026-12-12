import pytest
from tests.test_inventory_lock_guard import lock_world_magic_request

pytestmark = [pytest.mark.django_db]

def test_fixture_check(lock_world_magic_request, club, player, item):
    """Check if fixture works."""
    character, unlock = lock_world_magic_request
    print(f"Character: {character}")
    print(f"Lock reason: {character}")
