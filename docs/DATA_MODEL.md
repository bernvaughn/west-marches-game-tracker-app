# Data Model

This document describes the data model for the West Marches game tracker application.

## Adventure Contract Models

The adventure contract introduces several new models to support choose-your-own-adventure mechanics in downtime actions:

### AdventurePrompt
Represents a prompt in the adventure tree. Each prompt belongs to an action and can be marked as the root prompt for that action.

**Fields:**
- `action` (ForeignKey): The DowntimeAction this prompt belongs to
- `text` (TextField): The prompt text
- `order` (PositiveIntegerField): The display order of the prompt
- `is_root` (BooleanField): True if this is the root prompt for the action

**Relationships:**
- `adventure_prompts` (reverse relation from DowntimeAction)

### AdventureChoice
Represents a choice made by the player at a prompt. Each choice can lead to another prompt or an outcome.

**Fields:**
- `prompt` (ForeignKey): The AdventurePrompt this choice belongs to
- `label` (CharField): The display label for the choice
- `hint` (CharField): Optional hint text
- `order` (PositiveIntegerField): The display order of the choice
- `gate_kind` (CharField): Type of gate for this choice (empty, item, tag, ability)
- `gate_item` (ForeignKey): Item for item gate (null if not item gate)
- `gate_tag` (ForeignKey): Item for tag gate (null if not tag gate)
- `gate_ability` (CharField): Ability name for ability gate
- `gate_min` (SmallIntegerField): Minimum quantity for ability gate (1-30)
- `next_prompt` (ForeignKey): The next prompt if this choice leads to another prompt (null if leads to outcome)
- `outcome` (ForeignKey): The outcome if this choice ends the adventure (null if leads to another prompt)

**Relationships:**
- `choices` (reverse relation from AdventurePrompt)
- `parent_choice` (reverse relation from AdventurePrompt)
- `choice` (reverse relation from AdventureOutcome)

### AdventureOutcome
Represents the final outcome of an adventure path.

**Fields:**
- `action` (ForeignKey): The DowntimeAction this outcome belongs to
- `text` (TextField): The outcome text
- `weight` (PositiveIntegerField): Weight for probability calculation
- `order` (PositiveIntegerField): Display order of the outcome

**Relationships:**
- `adventure_outcomes` (reverse relation from DowntimeAction)
- `entries` (reverse relation from DowntimeEntry)

### AdventureRun
Tracks a player's progress through an adventure run.

**Fields:**
- `character` (ForeignKey): The player character
- `action` (ForeignKey): The DowntimeAction being played
- `current_prompt` (ForeignKey): The current prompt in the adventure (null if finished)
- `result` (OneToOneField): The completed DowntimeResult (null if not finished)
- `created` (DateTimeField): When the run was created
- `updated` (DateTimeField): When the run was last updated

**Relationships:**
- `steps` (reverse relation from AdventureRunStep)
- `adventure_prompts` (reverse relation from AdventurePrompt)

### AdventureRunStep
Tracks the history of choices made during an adventure run.

**Fields:**
- `run` (ForeignKey): The AdventureRun this step belongs to
- `order` (PositiveIntegerField): The step order
- `prompt_text` (CharField): Text of the prompt at this step
- `choice_label` (CharField): Label of the choice made at this step

**Relationships:**
- `adventure_runs` (reverse relation from AdventureRun)

### DowntimeEntry
Represents an entry in a downtime action. Can be either a regular entry or an outcome entry.

**Fields:**
- `action` (ForeignKey): The DowntimeAction this entry belongs to
- `label` (CharField): The display label
- `weight` (PositiveIntegerField): Weight for probability calculation
- `coins` (IntegerField): Coin reward
- `order` (PositiveIntegerField): Display order
- `outcome` (ForeignKey): The AdventureOutcome this entry belongs to (null for plain entries)
- `shown` (BooleanField): Whether this entry is shown in the UI

**Relationships:**
- `entries` (reverse relation from DowntimeAction)
- `results` (reverse relation from DowntimeResult)
- `entries` (reverse relation from AdventureOutcome)

### DowntimeResult
Represents the result of a completed adventure run.

**Fields:**
- `character` (ForeignKey): The player character
- `action` (ForeignKey): The DowntimeAction played
- `entry` (ForeignKey): The DowntimeEntry that was chosen
- `ledger_entry` (OneToOneField): The ledger entry created
- `path` (JSONField): List of prompt and choice snapshots representing the adventure path

**Relationships:**
- `adventure_run` (OneToOneField from AdventureRun)
- `entry` (reverse relation from DowntimeEntry)

### DowntimePointRequest
Tracks requests for downtime points.

**Fields:**
- `club` (ForeignKey): The club this request belongs to
- `requested_by` (ForeignKey): The membership requesting the points
- `characters` (ManyToManyField): Characters affected by this request
- `points` (PositiveIntegerField): Number of points requested
- `note` (TextField): Optional note
- `status` (CharField): Current status (pending, approved, declined)
- `decided_by` (ForeignKey): The membership that decided the request
- `decided_at` (DateTimeField): When the request was decided
- `created` (DateTimeField): When the request was created

**Relationships:**
- `decided_downtime_requests` (reverse relation from Membership)

## Key Changes from Previous Model

1. Added `adventure_prompts` related name to DowntimeAction
2. Added `adventure_outcomes` related name to DowntimeAction
3. Added `adventure_runs` related name to DowntimeAction
4. Added `adventure_runs` related name to AdventureRun
5. Added `adventure_prompts` related name to AdventureRun
6. Added `adventure_runs` related name to AdventureRunStep
7. Added `outcome` related name to DowntimeEntry
8. Added `path` JSONField to DowntimeResult
9. Added `shown` BooleanField to DowntimeEntry
10. Added `adventure` property method to DowntimeAction

## Audit Summary

All existing `.entries` readers have been updated to use `plain_entries()` method or check for `outcome__isnull=True` to ensure adventure actions (which have no plain entries) are handled correctly.

The `spend` service now properly rejects adventure actions with a clear error message.

The `is_adventure` property on DowntimeAction correctly identifies adventure actions.

## Models Summary

**New Models:**
- AdventurePrompt
- AdventureChoice
- AdventureOutcome
- AdventureRun
- AdventureRunStep

**Extended Models:**
- DowntimeAction (added adventure_prompts, adventure_outcomes, adventure_runs, is_adventure)
- DowntimeEntry (added outcome, shown)
- DowntimeResult (added path)
- DowntimeEntry (added outcome, shown)

**Relationships:**
- AdventurePrompt → AdventureChoice → AdventureOutcome
- AdventureRun → AdventureRunStep
- AdventureRun → AdventureRunStep
- AdventureRun → AdventureRun → DowntimeResult
- DowntimeEntry → AdventureOutcome
- DowntimeResult → DowntimeEntry