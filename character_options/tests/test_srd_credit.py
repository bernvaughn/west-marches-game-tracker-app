"""SRD credit lines: one per edition among the listed SRD rows."""

import pytest
from django.urls import reverse

from character_options.models import Feat
from character_options.srd_credit import SRD_51, SRD_521, credits_for

V51 = "System Reference Document 5.1"
V521 = "System Reference Document 5.2.1"


@pytest.mark.story("U334")
@pytest.mark.parametrize(
    ("editions", "expected"),
    [
        (["2014"], (SRD_51,)),
        (["2024"], (SRD_521,)),
        ([""], (SRD_51, SRD_521)),
        (["2024", "2014"], (SRD_51, SRD_521)),
        ([], ()),
    ],
)
def test_credits_for(editions, expected):
    assert credits_for(editions) == expected


def page(club, admin, login):
    url = reverse("character_options:feat_list", args=[club.slug])
    return login(admin).get(url).content.decode()


@pytest.mark.django_db
@pytest.mark.story("U334")
def test_2014_only_list(club, club_admin, login):
    Feat.objects.create(club=club, name="Grappler", is_srd=True, edition="2014")
    html = page(club, club_admin, login)
    assert V51 in html and V521 not in html


@pytest.mark.django_db
@pytest.mark.story("U334")
def test_2024_only_list(club, club_admin, login):
    Feat.objects.create(club=club, name="Alert", is_srd=True, edition="2024")
    html = page(club, club_admin, login)
    assert V521 in html and V51 not in html


@pytest.mark.django_db
@pytest.mark.story("U334")
def test_both_editions_and_non_srd(club, club_admin, login):
    Feat.objects.create(club=club, name="Mine", edition="2014")
    assert "This work includes" not in page(club, club_admin, login)
    Feat.objects.create(club=club, name="Both", is_srd=True, edition="")
    html = page(club, club_admin, login)
    assert V51 in html and V521 in html
