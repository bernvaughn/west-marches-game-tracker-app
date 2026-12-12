"""Enchantment seed data and seeder.

This module contains the example enchantment table (U216) and the
`seed_club_enchantments` function that creates missing enchantments and
their required tags for a club. It is idempotent: a second run creates
nothing new.
"""

from __future__ ations

from dataclasses import dataclass
from typing import List, Tuple, Set

from items/models import Enchantment, ItemTag  # Fix import path
from items.tags import seed_club_tags