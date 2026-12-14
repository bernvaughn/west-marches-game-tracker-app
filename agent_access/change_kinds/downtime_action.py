from collections.abc import Callable
from dataclasses import dataclass
from types import SimpleNamespace

from django.db import transaction
from django.utils import timezone

from agent_access.mcp.limits import (
    MAX_DESCRIPTION,
    MAX_ENTRIES,
    MAX_ENTRY_ITEMS,
    MAX_INT,
    MAX_NAME,
)
from shops.buildings import Building

from .base import (
    ChangeInvalid,
    ChangeKind,
    ChangeNotApplicable,
    ChangeNotUndoable,
    DiffRow,
    fmt_value,
    validate_name,
)