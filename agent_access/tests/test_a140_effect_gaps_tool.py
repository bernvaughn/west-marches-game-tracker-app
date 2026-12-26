"""A140-A142: agents list features and feats whose text states a rule with no effect."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from accounts.models import Club
from agent_access.mcp.server import server  # noqa: F401
from character_options.models import Feat, FeatureOption, OptionFeature, Species

pytestmark = pytest.mark.django_db

AC_TEXT = (
    "While you wear no armor, your base AC is 10 + your Dexterity modifier "
    "+ your Charisma modifier."
)


def _gaps(mcp, secret, **args):
    status, result = mcp(secret, "list_effect_gaps", **args)
    assert status == 200 and not result.get("isError"), result
    return result["structuredContent"]


@pytest.mark.story("A140")
def test_lists_feature_gap_with_suggested_effect(mcp, gm_connection, club):
    species = Species.objects.create(club=club, name="Khoravar")
    feature = OptionFeature.objects.create(
        club=club, species=species, name="Natural Armor", description=AC_TEXT
    )
    data = _gaps(mcp, gm_connection[1])
    assert data["total"] == 1
    row = data["gaps"][0]
    assert row["source_type"] == "feature"
    assert row["id"] == feature.pk
    assert row["owner"] == "Khoravar"
    assert row["hint_key"] == "ac_base"
    assert row["suggested_effect"]["target"] == "ac_base"
    assert row["suggested_effect"]["ability"] == "charisma"
    assert "id" not in row["suggested_effect"]
    assert row["dismissed"] is False


@pytest.mark.story("A141")
def test_lists_feats_and_options_for_this_club_only(mcp, gm_connection, club):
    species = Species.objects.create(club=club, name="Elf")
    feature = OptionFeature.objects.create(club=club, species=species, name="Gift")
    FeatureOption.objects.create(feature=feature, name="Armor", description=AC_TEXT)
    Feat.objects.create(club=club, name="Tough", category="general", description=AC_TEXT)
    other = Club.objects.create(name="Other", slug="other-club")
    Feat.objects.create(club=other, name="Foreign", description=AC_TEXT)

    data = _gaps(mcp, gm_connection[1])
    kinds = {r["source_type"]: r for r in data["gaps"]}
    assert set(kinds) == {"feature_option", "feat"}
    assert kinds["feature_option"]["feature_id"] == feature.pk
    assert kinds["feature_option"]["owner"] == "Elf"
    assert kinds["feat"]["owner"] == "general"
    assert "Foreign" not in {r["name"] for r in data["gaps"]}
    only = _gaps(mcp, gm_connection[1], source_type="feat")
    assert [r["name"] for r in only["gaps"]] == ["Tough"]


@pytest.mark.story("A142")
def test_covered_and_dismissed_hidden_unless_asked(mcp, gm_connection, club):
    Feat.objects.create(
        club=club,
        name="Covered",
        description=AC_TEXT,
        effects=[{"id": "e1", "target": "ac_base", "amount": "ability_mod"}],
    )
    Feat.objects.create(
        club=club, name="Dismissed", description=AC_TEXT, effect_hints_dismissed=["ac_base"]
    )
    assert _gaps(mcp, gm_connection[1])["total"] == 0
    data = _gaps(mcp, gm_connection[1], include_dismissed=True)
    assert [(r["name"], r["dismissed"]) for r in data["gaps"]] == [("Dismissed", True)]


@pytest.mark.story("A142")
def test_query_count_stays_flat(mcp, gm_connection, club):
    def make(i):
        species = Species.objects.create(club=club, name=f"S{i}")
        feature = OptionFeature.objects.create(
            club=club, species=species, name=f"F{i}", description=AC_TEXT
        )
        FeatureOption.objects.create(feature=feature, name=f"O{i}", description=AC_TEXT)
        Feat.objects.create(club=club, name=f"T{i}", description=AC_TEXT)

    make(0)
    _gaps(mcp, gm_connection[1])
    with CaptureQueriesContext(connection) as one:
        assert _gaps(mcp, gm_connection[1])["total"] == 3
    for i in range(1, 5):
        make(i)
    with CaptureQueriesContext(connection) as five:
        assert _gaps(mcp, gm_connection[1])["total"] == 15
    assert len(five.captured_queries) == len(one.captured_queries)


@pytest.mark.story("A142")
def test_describe_mcp_documents_tool(mcp, gm_connection):
    status, result = mcp(gm_connection[1], "describe_mcp")
    assert status == 200
    assert "list_effect_gaps" in str(result)
