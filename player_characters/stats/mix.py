"""Shared helpers for the mix cards (U179, U180, U181).

Pure functions: normalise character labels, tally them, and take the top 10.
Cards call the data layer themselves; this module never queries the database.
"""

from player_characters.stats.ranking import top_n


def label(char, kind):
    """Return a character's species or class label.

    The typed text wins over the picked option. Blanks return ``""``.
    Spaces are collapsed and the result is stripped.
    """
    if kind == "species":
        typed = char.species or ""
        option = char.species_option
    else:
        typed = char.char_class or ""
        option = char.class_option

    text = " ".join(typed.split())
    if text:
        return text
    if option is not None:
        return " ".join(option.name.split())
    return ""


def tally(labels):
    """Group labels by their normalised form, skipping blanks.

    Labels are normalised by collapsing spaces and casefolding, so
    "Half-Elf", "half-elf" and "Half-Elf   " count together. The
    returned name is the most common original spelling; ties go to the
    first spelling alphabetically (case-insensitive, then by exact
    spelling for stability).
    """
    groups: dict[str, list[str]] = {}
    for text in labels:
        normalized = " ".join(text.split()).casefold()
        if not normalized:
            continue
        groups.setdefault(normalized, []).append(text)

    rows = []
    for spellings in groups.values():
        counts: dict[str, int] = {}
        for text in spellings:
            counts[text] = counts.get(text, 0) + 1
        most_common = max(counts.values())
        best = sorted(
            (text for text, count in counts.items() if count == most_common),
            key=lambda text: (text.lower(), text),
        )[0]
        rows.append({"name": best, "count": len(spellings)})

    rows.sort(key=lambda row: (-row["count"], row["name"].lower()))
    return rows


def top_rows(tallies):
    """Return the top 10 tallies as plain ``{"rank", "name", "count"}`` dicts.

    Ties share a rank (standard competition ranking); a tied tenth place
    pulls in every tied row.
    """
    ranked = top_n(tallies, key=lambda row: row["count"], n=10)
    return [
        {"rank": entry.rank, "name": entry.row["name"], "count": entry.value} for entry in ranked
    ]
