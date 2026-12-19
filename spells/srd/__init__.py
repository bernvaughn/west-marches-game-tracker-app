"""The SRD 5.2.1 spell data: 339 spells with their full text, under CC-BY-4.0."""

import json
from functools import cache
from pathlib import Path

DATA_PATH = Path(__file__).with_name("srd_5_2_1.json")


@cache
def load_srd_data():
    """Return the parsed JSON: ``source``, ``attribution`` and ``spells``."""
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))


def load_srd_spells():
    """Return the list of SRD 5.2.1 spells. Each is a dict of ``Spell`` fields and ``classes``."""
    return load_srd_data()["spells"]
