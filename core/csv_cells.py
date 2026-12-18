"""Spreadsheet-safe CSV cells and a streaming CSV response."""

import csv
from decimal import Decimal

from django.http import StreamingHttpResponse

GUARDED = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value):
    """Guard a cell against CSV formula injection.

    ``None`` becomes ``""``. Numbers pass unchanged. Text that starts with a guarded
    character, or with quotes then a guarded character, gets a leading ``'``. So
    ``unguard(safe_cell(s)) == s`` for every string.
    """
    if value is None:
        return ""
    if isinstance(value, (int, float, Decimal)):
        return value
    text = str(value)
    if text[:1] in GUARDED + ("'",) and text and text.lstrip("'")[:1] in GUARDED:
        return "'" + text
    return text


def unguard(text):
    """Remove one leading ``'`` when the next character is a guarded one."""
    if text[:1] == "'" and text.lstrip("'")[:1] in GUARDED:
        return text[1:]
    return text


class _Echo:
    def write(self, value):
        return value


def csv_response(filename, header, rows):
    """Stream a UTF-8 CSV file with a byte order mark. ``rows`` may be a generator."""
    writer = csv.writer(_Echo())

    def lines():
        yield "﻿"
        yield writer.writerow([safe_cell(c) for c in header])
        for row in rows:
            yield writer.writerow([safe_cell(c) for c in row])

    name = "".join(ch for ch in filename if ch not in '"\\\r\n')
    response = StreamingHttpResponse(lines(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    return response
