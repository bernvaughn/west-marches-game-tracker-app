"""Tests for demo seed functionality with pets.

These tests verify that the demo seed command creates pets correctly
and that the seed is idempotent.
"""

import pytest
from django.core.management import call_command
from django.db import IntegrityError
from django.utils import timezone

from pets.models import Pet


@pytest.mark.django_db
def test_demo_seed_creates_pets():
    """Test that demo seed creates the expected pets."""
    call_command("seed_demo", verbosity=0)
    
    club = Pet.objects.get(character__club__slug="demo")
    # Check that all three demo pets exist
    aria = Pet.objects.get(name="Aria Windrunner", character__club=club)
    borin = Pet.objects.get(name="Borin Stonefist", character__club=club)
    wren = Pet.objects.get(name="Wren Thistledown", character__club=club)
    
    assert aria.is_active
    assert aria.shown_to_others
    assert aria.status == "owned"
    
    assert borin.is_active
    assert borin.shown_to_others
    assert borin.status == "owned"
    
    assert not wren.is_active
    assert not wren.shown_to_others
    assert wren.status == "owned"


@pytest.mark.django_db
def test_demo_seed_is_idempotent():
    """Test that running seed_demo twice creates no duplicates."""
    call_command("seed_demo", verbosity=0)
    first_count = Pet.objects.filter(character__club__slug="demo").count()
    
    call_command("seed_demo", verbosity=0)
    second_count = Pet.objects.filter(character__club__slug="demo").count()
    
    assert first_count == second_count
    # Should be exactly 3 pets (Aria, Borin, Wren)
    assert first_count == 3


@pytest.mark.django_db
def test_demo_seed_pets_have_correct_attributes():
    """Test that demo pets have the correct attributes."""
    call_command("seed_demo", verbosity=0)
    
    club = Pet.objects.get(character__club__slug="demo")
    
    # Aria Windrunner - active, shown
    aria = Pet.objects.get(name="Aria Windrunner", character__club=club)
    assert aria.is_active
    assert aria.shown_to_others
    assert aria.status == "owned"
    assert aria.kind == "squirrel"
    assert aria.symbol == "🐿️"
    assert aria.value_cp == 150
    
    # Borin Stonefist - active, shown
    borin = Pet.objects.get(name="Borin Stonefist", character__club=club)
    assert borin.is_active
    assert borin.shown_to_others
    assert borin.status == "owned"
    assert borin.kind == "tiger"
    assert borin.symbol == "🐯"
    assert borin.value_cp == 200
    
    # Wren Thistledown - hidden, not active
    wren = Pet.objects.get(name="Wren Thistledown", character__club=club)
    assert not wren.is_active
    assert not wren.shown_to_others
    assert wren.status == "owned"
    assert wren.kind == "owl"
    assert wren.symbol == "🦉"
    assert wren.value_cp == 100


@pytest.mark.django_db
def test_demo_seed_pets_no_duplicate_history_entries():
    """Test that demo seed doesn't create duplicate history entries."""
    call_command("seed_demo", verbosity=0)
    first_history_count = PetHistory.objects.count()
    
    call_command("seed_demo", verbosity=0)
    second_history_count = PetHistory.objects.count()
    
    assert first_history_count == second_history_count
    # Should be exactly 3 history entries (one per pet)
    assert first_history_count == 3


@pytest.mark.django_db
def test_demo_seed_pets_no_integrity_errors():
    """Test that demo seed doesn't violate model integrity constraints."""
    call_command("seed_demo", verbosity=0)
    
    club = Pet.objects.get(character__club__slug="demo")
    
    # Test one active pet per character constraint
    aria = Pet.objects.get(name="Aria Windrunner", character__club=club)
    assert aria.is_active
    
    # Try to create another active pet for the same character - should fail
    with pytest.raises(IntegrityError):
        Pet.objects.create(
            character__club=club,
            name="Another Aria",
            kind="squirrel",
            symbol="🐿️",
            is_active=True,
            status="owned",
        )
    
    # Test sold pet constraint
    borin = Pet.objects.get(name="Borin Stonefist", character__club=club)
    assert borin.status == "owned"
    
    # Try to create an active sold pet - should fail
    with pytest.raises(IntegrityError):
        with pytest.raises(IntegrityError):
            Pet.objects.create(
                character__club=club,
                name="Borin Active Sold",
                kind="tiger",
                symbol="🐯",
                is_active=True,
                status="sold",
            )


@pytest.mark.django_db
def test_demo_seed_pets_no_duplicate_names_or_kinds():
    """Test that demo pets have unique names and kinds."""
    call_command("seed_demo", verbosity=0)
    
    club = Pet.objects.get(character__club__slug="demo")
    names = set(Pet.objects.filter(character__club=club).values_list('name', flat=True))
    kinds = set(Pet.objects.filter(character__club=club).values_list('kind', flat=True))
    
    # Should have exactly 3 pets with unique names and kinds
    assert len(names) == 3
    assert len(kinds) == 3
    
    # Names should be the demo pet names
    expected_names = {"Aria Windrunner", "Borin Stonefist", "Wren Thistledown"}
    assert names == expected_names
    
    # Kinds should be the demo pet kinds
    expected_kinds = {"squirrel", "tiger", "owl"}
    assert kinds == expected_kinds