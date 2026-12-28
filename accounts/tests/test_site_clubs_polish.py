import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from accounts.models import Club, Membership, User

pytestmark = pytest.mark.django_db


def _rows(client):
    soup = BeautifulSoup(client.get(reverse("site_clubs")).content, "html.parser")
    return soup, soup.select("tbody tr")


def _wide(row):
    return row.select("td.wm-col-optional")


@pytest.mark.story("U376")
def test_nameless_owner_email_shows_once(site_admin, login):
    owner = User.objects.create_user("pt@example.com", password="pw")
    Club.objects.create(name="Nameless", slug="nameless", owner=owner)
    _, rows = _rows(login(site_admin))
    owner_cell = _wide(rows[0])[1].get_text(strip=True)
    assert owner_cell == "pt@example.com"


@pytest.mark.story("U376")
def test_named_owner_shows_name_and_email_once(site_admin, login):
    owner = User.objects.create_user("ann@example.com", password="pw", display_name="Ann")
    Club.objects.create(name="Named", slug="named", owner=owner)
    _, rows = _rows(login(site_admin))
    owner_cell = _wide(rows[0])[1].get_text(strip=True)
    assert owner_cell == "Ann (ann@example.com)"


@pytest.mark.story("U376")
def test_no_owner_plan_cell_is_a_dash(site_admin, login):
    Club.objects.create(name="Orphan", slug="orphan")
    _, rows = _rows(login(site_admin))
    assert _wide(rows[0])[2].get_text(strip=True) == "—"


@pytest.mark.story("U376")
def test_list_has_phone_summary_and_optional_columns(site_admin, login):
    owner = User.objects.create_user("ann@example.com", password="pw", display_name="Ann")
    Club.objects.create(name="Named", slug="named", owner=owner)
    soup, rows = _rows(login(site_admin))
    heads = soup.select("table.wm-data-table thead th")
    assert "d-sm-none" in heads[0]["class"]
    assert all("wm-col-optional" in th["class"] for th in heads[1:])
    summary = rows[0].select("td.d-sm-none")
    assert len(summary) == 1
    text = summary[0].get_text(" ", strip=True)
    assert "Named" in text and "Ann" in text and "Free" in text and "member" in text


@pytest.mark.story("U1380")
def test_new_club_form_labels_and_time_zone_note(site_admin, login):
    soup = BeautifulSoup(login(site_admin).get(reverse("site_club_new")).content, "html.parser")
    assert "Web address" in soup.find("label", attrs={"for": "id_slug"}).get_text()
    assert "/c/<web address>/" in soup.find(id="id_slug_helptext").get_text()
    note = "You can change the time zone later in Club settings."
    assert note in soup.find(id="id_timezone_helptext").get_text()
    assert soup.get_text().count(note) == 1


@pytest.mark.story("U1380")
def test_plan_badge_uses_email_name_not_unnamed(club, login):
    owner = User.objects.create_user("pt@example.com", password="pw")
    club.owner = owner
    club.save()
    Membership.objects.create(user=owner, club=club, is_club_admin=True)
    html = login(owner).get(reverse("club_home", args=[club.slug]), follow=True).content.decode()
    assert "Owner: pt" in html
    assert "Unnamed" not in html
    assert "Owner: pt@example.com" not in html
