"""SRD credit statements, one per SRD edition, and which rows need which."""

from dataclasses import dataclass

from character_options.editions import BOTH, EDITION_2014, EDITION_2024
from items.spell_scrolls import SRD_ATTRIBUTION, SRD_LICENSE_URL, SRD_SOURCE_URL


@dataclass(frozen=True)
class SrdCredit:
    label: str
    text: str
    source_url: str
    license_url: str


SRD_51 = SrdCredit(
    label="SRD 5.1",
    text=(
        'This work includes material taken from the System Reference Document 5.1 ("SRD 5.1") '
        "by Wizards of the Coast LLC and available at "
        "https://dnd.wizards.com/resources/systems-reference-document. The SRD 5.1 is licensed "
        "under the Creative Commons Attribution 4.0 International License available at "
        "https://creativecommons.org/licenses/by/4.0/legalcode."
    ),
    source_url="https://dnd.wizards.com/resources/systems-reference-document",
    license_url=SRD_LICENSE_URL,
)
SRD_521 = SrdCredit(
    label="SRD 5.2.1",
    text=SRD_ATTRIBUTION,
    source_url=SRD_SOURCE_URL,
    license_url=SRD_LICENSE_URL,
)
ALL_CREDITS = (SRD_51, SRD_521)


def credits_for(editions):
    """Credits needed by SRD rows of these editions, in ALL_CREDITS order."""
    seen = set(editions)
    both = BOTH in seen
    out = []
    if both or EDITION_2014 in seen:
        out.append(SRD_51)
    if both or EDITION_2024 in seen:
        out.append(SRD_521)
    return tuple(out)
