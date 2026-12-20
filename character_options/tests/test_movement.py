import pytest

from character_options.models import Species
from character_options.movement import clean_sizes, clean_speeds, size_text, speed_rows

pytestmark = pytest.mark.story("U845")


def test_clean_sizes_orders_and_dedupes():
    assert clean_sizes(["Medium", "small", "MEDIUM"]) == ["small", "medium"]
    assert clean_sizes([]) == []


@pytest.mark.parametrize("raw", ["small", None, [1], ["huge"]])
def test_clean_sizes_rejects(raw):
    with pytest.raises(ValueError):
        clean_sizes(raw)


def test_clean_speeds_keeps_and_drops():
    raw = {"swim": 30, "fly": "Walk", "climb": None}
    assert clean_speeds(raw) == {"swim": 30, "fly": "walk"}
    assert clean_speeds({"swim": ""}) == {}
    assert clean_speeds({"fly": 0, "climb": 120}) == {"fly": 0, "climb": 120}


@pytest.mark.parametrize(
    "raw",
    [[], {"burrow": 10}, {"swim": True}, {"swim": 1.5}, {"swim": "30"}, {"swim": -1}, {"fly": 121}],
)
def test_clean_speeds_rejects(raw):
    with pytest.raises(ValueError):
        clean_speeds(raw)


def test_size_text():
    assert size_text([]) == ""
    assert size_text(None) == ""
    assert size_text(["medium"]) == "Medium"
    assert size_text(["medium", "small"]) == "Small or Medium"
    assert size_text(["medium", "tiny", "small"]) == "Tiny, Small or Medium"


def test_speed_rows():
    species = Species(name="X", speed=30, speeds={"climb": 20, "swim": "walk"})
    assert speed_rows(species) == [
        {"kind": "swim", "label": "Swim", "feet": 30, "equals_walk": True},
        {"kind": "climb", "label": "Climb", "feet": 20, "equals_walk": False},
    ]
    assert speed_rows(Species(name="Y", speeds={"swim": "walk"}))[0]["feet"] is None
    assert speed_rows(Species(name="Z", speeds={"burrow": 5, "fly": ""})) == []
    assert speed_rows(Species(name="W", speeds=["bad"])) == []


@pytest.mark.django_db
def test_species_saves_sizes_and_speeds(club):
    species = Species.objects.create(
        club=club, name="Test", sizes=["small", "medium"], speeds={"fly": 30}
    )
    species.refresh_from_db()
    assert species.sizes == ["small", "medium"]
    assert species.speeds == {"fly": 30}
    fresh = Species.objects.create(club=club, name="Plain")
    fresh.refresh_from_db()
    assert (fresh.sizes, fresh.speeds) == ([], {})
