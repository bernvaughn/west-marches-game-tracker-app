import pytest
from django.core.management import call_command

from accounts.models import Club
from character_options.models import Feat, OptionFeature, Subclass
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features


def _counts(club):
    return (
        OptionFeature.objects.for_club(club).filter(edition="2014").count(),
        Subclass.objects.for_club(club).filter(edition="2014").count(),
        Feat.objects.for_club(club).filter(edition="2014").count(),
    )


@pytest.mark.story("U372")
@pytest.mark.django_db
def test_command_adds_2014_set_once():
    club = Club.objects.create(name="Gate Club")
    seed_default_options(club)
    seed_srd_features(club, editions=("2024",))
    assert _counts(club) == (0, 0, 0)

    call_command("seed_srd_features", "--all", "--apply")
    first = _counts(club)
    assert all(first)

    call_command("seed_srd_features", "--all", "--apply")
    assert _counts(club) == first
