from decimal import Decimal

import pytest
from django.http import StreamingHttpResponse

from core.csv_cells import csv_response, safe_cell, unguard

STORY = "U590"
GUARDS = ["=", "+", "-", "@", "\t", "\r"]
TRICKY = ["", "abc", "=1+1", "'=x", "''=x", "'", "'abc", "\t x", "-5", "@SUM(A1)", "\rx", "'\tx"]


def body(response):
    return b"".join(response.streaming_content)


@pytest.mark.story(STORY)
@pytest.mark.parametrize("char", GUARDS)
def test_safe_cell_guards_each_prefix(char):
    assert safe_cell(char + "x") == "'" + char + "x"


@pytest.mark.story(STORY)
def test_safe_cell_plain_values():
    assert safe_cell("abc") == "abc"
    assert safe_cell("") == ""
    assert safe_cell(None) == ""
    assert safe_cell(0) == 0
    assert safe_cell(-5) == -5
    assert safe_cell(Decimal("-1.50")) == Decimal("-1.50")
    assert safe_cell("'=x") == "''=x"
    assert safe_cell("''=x") == "'''=x"
    assert safe_cell("'abc") == "'abc"


@pytest.mark.story(STORY)
@pytest.mark.parametrize("char", GUARDS)
def test_unguard_each_prefix(char):
    assert unguard("'" + char + "x") == char + "x"


@pytest.mark.story(STORY)
def test_unguard_leaves_other_text():
    assert unguard("abc") == "abc"
    assert unguard("'") == "'"
    assert unguard("'abc") == "'abc"


@pytest.mark.story(STORY)
@pytest.mark.parametrize("text", TRICKY)
def test_round_trip(text):
    assert unguard(safe_cell(text)) == text


@pytest.mark.story(STORY)
def test_csv_response_headers_and_body():
    response = csv_response('a"b\\c.csv', ["=h", "n"], [["-x", 3], [None, "ok"]])
    assert isinstance(response, StreamingHttpResponse)
    assert response["Content-Type"] == "text/csv; charset=utf-8"
    assert response["Content-Disposition"] == 'attachment; filename="abc.csv"'
    data = body(response)
    assert data.startswith(b"\xef\xbb\xbf")
    assert data[3:].decode() == "'=h,n\r\n'-x,3\r\n,ok\r\n"


@pytest.mark.story(STORY)
def test_csv_response_streams_lazily():
    seen = []

    def rows():
        for i in range(3):
            seen.append(i)
            yield [i]

    response = csv_response("x.csv", ["n"], rows())
    assert seen == []
    chunks = iter(response.streaming_content)
    next(chunks)
    next(chunks)
    assert seen == []
    next(chunks)
    assert seen == [0]
