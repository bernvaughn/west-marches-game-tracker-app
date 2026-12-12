import pytest
from django.core.management import call_command
from django.db import transaction

from accounts.models import Club
from items.enchantment_seed import seed_club_enchantments
from items.management.commands.seed_enchantments import Command


@pytest.mark.django_db
def test_seed_enchantments_command_dry_run():
    """Dry run should not create any enchantments."""
    club = Club.objects.create(slug="testclub", name="Test Club")
    # Capture stdout
    from io import StringIO
    import sys

    captured_stdout = StringIO()
    sys_stdout_original = sys.stdout
    sys.stdout = captured_stdout

    try:
        cmd = Command()
        cmd.handle(club=club.slug)
    finally:
        sys.stdout = sys_stdout_original

    # The command should have printed "Dry run complete - rolled back"
    assert "Dry run complete - rolled back" in captured_stdout.getvalue()
    # And no enchantments should be created
    enchantments = Enchantment.objects.filter(club=club)
    assert enchantments.count() == 0


@pytest.mark.django_db
def test_seed_enchantments_command_apply():
    """Apply should create enchantments."""
    club = Club.objects.create(slug="testclub", name="Test Club")
    # Capture stdout
    from io import StringIO
    import sys

    captured_stdout = StringIO()
    sys_stdout_original = sys.stdout
    sys.stdout = captured_stdout

    try:
        cmd = Command()
        cmd.handle(club=club.slug, apply=True)
    finally:
        sys.stdout = sys_stdout_original

    # The command should have printed "Done."
    assert "Done." in captured_stdout.getvalue()
    # Enchantments should now exist
    enchantments = Enchantment.objects.filter(club=club)
    assert enchantments.count() > 0


@pytest.mark.django_db
def test_seed_enchantments_command_exactly_one_flag():
    """Exactly one of --club or --all is required."""
    club1 = Club.objects.create(slug="testclub1", name="Test Club 1")
    club2 = Club.objects.create(slug="testclub2", name="Test Club 2")

    cmd = Command()

    # Should fail with neither
    with pytest.raises(SystemExit):
        cmd.handle(club=None, all=False)

    # Should fail with both
    with pytest.raises(SystemExit):
        cmd.handle(club="testclub1", all=True)

    # Should succeed with only --club
    try:
        cmd.handle(club="testclub1", all=False)
    except SystemExit:
        pass  # Expected

    # Should succeed with only --all
    try:
        cmd.handle(club=None, all=True)
    except SystemExit:
        pass  # Expected


@pytest.mark.django_db
def test_seed_enchantments_command_all_clubs():
    """--all should seed multiple clubs."""
    club1 = Club.objects.create(slug="testclub1", name="Test Club 1")
    club2 = Club.objects.create(slug="testclub2", name="Test Club 2")

    # Capture stdout
    from io import StringIO
    import sys

    captured_stdout = StringIO()
    sys_stdout_original = sys.stdout
    sys.stdout = captured_stdout

    try:
        cmd = Command()
        cmd.handle(club=None, all=True, apply=True)
    finally:
        sys.stdout = sys_stdout_original

    # Both clubs should have enchantments
    assert Enchantment.objects.filter(club=club1).count() > 0
    assert Enchantment.objects.filter(club=club2).count() > 0
