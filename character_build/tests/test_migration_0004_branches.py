"""Migration 0004 on a database from the previous release, built with the executor.

Migration to the parents of 0004 (0003_parts_and_adjustments) then to 0004_move_perception_bonus.

At the 0003 state the ``character_ac`` app is not installed, so ``_load_worn`` returns
``None`` and ``condition_holds("no_armor", None)`` returns ``None``. The ``no_armor``
effect is therefore skipped, not applied. The +1 adjustment comes from the gap between
the hand-entered base (10 + perception_bonus = 16) and the worked value (15), not from
armour being worn. This test covers the "stored bonus moved to adjustment" branch, not
the worn-armour branch.
"""

import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


SCRIPT = textwrap.dedent(
    """
    import os
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
    import django
    django.setup()
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    # Migrate to the parents of 0004 (0003_parts_and_adjustments)
    target_parents = [("character_build", "0003_parts_and_adjustments")]
    executor = MigrationExecutor(connection)
    executor.migrate(target_parents)
    apps = executor.loader.project_state(target_parents).apps

    # Create rows as described in the plan
    # Club, User, Membership
    User = apps.get_model("accounts", "User")
    Club = apps.get_model("accounts", "Club")
    Membership = apps.get_model("accounts", "Membership")
    user = User.objects.create(email="old@example.com")
    club = Club.objects.create(name="Old", slug="old")
    member = Membership.objects.create(user=user, club=club)

    # Classes: Fighter and Rogue
    CharacterClass = apps.get_model("character_options", "CharacterClass")
    Fighter = CharacterClass.objects.create(club=club, name="Fighter")
    Rogue = CharacterClass.objects.create(club=club, name="Rogue")

    # Character "Multi"
    Character = apps.get_model("player_characters", "Character")
    multi = Character.objects.create(
        club=club,
        owner=member,
        name="Multi",
        class_option=Fighter,
        level=3,
        wisdom=12,
        perception_bonus=6,
    )

    # Subclass Champion (Fighter)
    Subclass = apps.get_model("character_options", "Subclass")
    champion = Subclass.objects.create(
        club=club,
        character_class=Fighter,
        name="Champion",
    )

    # OptionFeatures:
    # - Fighter level 1, choice_kind="skill", choice_count=1
    # - Fighter level 1, choice_kind="subclass"
    # - Champion level 1, effect {"target": "passive_perception",
    #   "amount": "fixed", "value": 1, "condition": "no_armor"}
    # - Rogue level 1, class_role="added", choice_kind="expertise", choice_count=1

    OptionFeature = apps.get_model("character_options", "OptionFeature")

    # Fighter level 1, skill choice
    OptionFeature.objects.create(
        club=club,
        character_class=Fighter,
        level=1,
        choice_kind="skill",
        choice_count=1,
        name="PerceptionSkill",
    )

    # Fighter level 1, subclass choice
    OptionFeature.objects.create(
        club=club,
        character_class=Fighter,
        level=1,
        choice_kind="subclass",
        name="ChampionSubclass",
    )

    # Champion level 1, effect (linked to the Champion subclass)
    OptionFeature.objects.create(
        club=club,
        subclass=champion,
        level=1,
        effects=[
            {
                "target": "passive_perception",
                "amount": "fixed",
                "value": 1,
                "condition": "no_armor",
            },
        ],
        name="ChampionPerception",
    )

    # Rogue level 1, expertise choice
    OptionFeature.objects.create(
        club=club,
        character_class=Rogue,
        level=1,
        class_role="added",
        choice_kind="expertise",
        choice_count=1,
        name="RogueExpertise",
    )

    CharacterAddedClass = apps.get_model("player_characters", "CharacterAddedClass")
    CharacterAddedClass.objects.create(
        character=multi,
        character_class=Rogue,
        levels=1,
        position=0,
    )

    # Three CharacterChoice rows:
    # - skill perception (skill feature)
    # - subclass Champion (subclass feature)
    # - skill perception (expertise feature)
    CharacterChoice = apps.get_model("character_build", "CharacterChoice")
    CharacterChoice.objects.create(
        character=multi,
        feature_id=OptionFeature.objects.get(name="PerceptionSkill").pk,
        slot=0,
        skill="perception",
    )
    CharacterChoice.objects.create(
        character=multi,
        feature_id=OptionFeature.objects.get(name="ChampionSubclass").pk,
        slot=0,
        subclass=champion,
    )
    CharacterChoice.objects.create(
        character=multi,
        feature_id=OptionFeature.objects.get(name="RogueExpertise").pk,
        slot=0,
        skill="perception",
    )

    # ProficiencyMark (kind="skill", key="perception")
    ProficiencyMark = apps.get_model("character_build", "ProficiencyMark")
    ProficiencyMark.objects.create(
        character=multi,
        kind="skill",
        key="perception",
        level="proficient",
    )

    # Migrate to [node] (0004_move_perception_bonus)
    node = ("character_build", "0004_move_perception_bonus")
    executor.loader.build_graph()
    executor.migrate([node])

    # Assert one NumberAdjustment exists: ("Multi", "passive_perception", 1)
    NumberAdjustment = apps.get_model("character_build", "NumberAdjustment")
    rows = NumberAdjustment.objects.filter(
        character=multi,
        target="passive_perception",
        key="",
    )
    assert len(rows) == 1, f"Expected 1 NumberAdjustment, got {len(rows)}"
    adj = rows[0]
    assert adj.amount == 1, f"Expected amount 1, got {adj.amount}"

    # Run migration again
    import importlib
    migration_module = importlib.import_module(
        "character_build.migrations.0004_move_perception_bonus"
    )
    migration_module.forwards(apps, None)

    # Assert count of NumberAdjustmentChange is still 1 and amount still 1
    NumberAdjustmentChange = apps.get_model("character_build", "NumberAdjustmentChange")
    changes = NumberAdjustmentChange.objects.filter(
        character=multi,
        target="passive_perception",
        key="",
    )
    assert len(changes) == 1, f"Expected 1 NumberAdjustmentChange, got {len(changes)}"
    change = changes[0]
    assert change.new_amount == 1, f"Expected new_amount 1, got {change.new_amount}"
    """
)


@pytest.mark.story("U714")
def test_migration_0004_branches_runs_on_rows_from_the_previous_release(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "DJANGO_SETTINGS_MODULE"}
    env.update(DJANGO_DEBUG="1", DATABASE_PATH=str(tmp_path / "db.sqlite3"))
    result = subprocess.run(
        [sys.executable, "-c", SCRIPT],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert result.returncode == 0, result.stderr[-2000:]
