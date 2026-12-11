"""Refusal exception and RenameReport dataclass for the rename service."""

from dataclasses import dataclass, field


class Refusal(Exception):
    """A step refuses to proceed; the whole run is rolled back."""


@dataclass
class RenameReport:
    """Report of a rename_seeded_items run."""

    renames: list[str] = field(default_factory=list)  # "old_name -> new_name"
    merges: list[str] = field(default_factory=list)  # "source_name -> target_name"
    splits: list[str] = field(default_factory=list)  # "old_case -> Map Case + Scroll Case"
    left_alone: list[str] = field(default_factory=list)  # "item_name: reason"
    refusals: list[str] = field(default_factory=list)  # refusal reason
    nothing_to_do: bool = False
