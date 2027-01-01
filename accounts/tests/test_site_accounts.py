import pytest
from bs4 import BeautifulSoup
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, Plan, User
from sandbox.models import DemoSandbox
from tests.html_utils import strip_tokens, visible_text

pytestmark = pytest.mark.django_db


def _owner(email="owner@example.com", plan=Plan.PLUS):
    return User.objects.create_user(email, password="pw", display_name="Olive", plan=plan)


def _post(client, user, plan, **extra):
    return client.post(reverse("site_account_plan", args=[user.pk]), {"plan": plan, **extra})


@pytest.mark.story("U376")
def test_anonymous_redirects(client):
    assert client.get(reverse("site_accounts")).status_code == 302


@pytest.mark.story("U376")
def test_non_admins_get_403(login, player, club_admin):
    target = _owner()
    for user in (player, club_admin):
        c = login(user)
        assert c.get(reverse("site_accounts")).status_code == 403
        assert _post(c, target, "free").status_code == 403
    target.refresh_from_db()
    assert target.plan == Plan.PLUS


@pytest.mark.story("U376")
def test_list_shows_columns_and_search(login, site_admin, club):
    owner = _owner()
    club.owner = owner
    club.save()
    box = Club.objects.create(name="Box", slug="box", owner=owner)
    visitor = User.objects.create_user("v@example.com", password="pw")
    DemoSandbox.objects.create(club=box, visitor=visitor, slot=1)
    c = login(site_admin)
    text = visible_text(c.get(reverse("site_accounts")).content.decode())
    assert "owner@example.com" in text and "Olive" in text and "Plus" in text
    row = next(u for u in c.get(reverse("site_accounts")).context["page_obj"] if u == owner)
    assert row.owned == 1
    found = c.get(reverse("site_accounts"), {"q": "owner@"}).context["page_obj"]
    assert [u.email for u in found] == ["owner@example.com"]


@pytest.mark.story("U376")
@pytest.mark.parametrize("plan", ["free", "plus", "max", "unlimited"])
def test_set_each_plan(login, site_admin, plan):
    target = _owner(plan=Plan.FREE if plan != "free" else Plan.MAX)
    c = login(site_admin)
    resp = _post(c, target, plan, q="owner")
    assert resp.status_code == 302 and resp.url.endswith("?q=owner")
    target.refresh_from_db()
    assert target.plan == plan
    assert "is now on the" in visible_text(c.get(resp.url).content.decode())


@pytest.mark.story("U376")
def test_invalid_plan(login, site_admin):
    target = _owner()
    assert _post(login(site_admin), target, "gold").status_code == 400
    target.refresh_from_db()
    assert target.plan == Plan.PLUS


@pytest.mark.story("U376")
def test_downgrade_changes_nothing_else(login, site_admin, player):
    owner = _owner(plan=Plan.UNLIMITED)
    clubs = [Club.objects.create(name=f"K{i}", slug=f"k{i}", owner=owner) for i in range(2)]
    Membership.objects.create(user=player, club=clubs[0])
    before = list(Club.objects.filter(owner=owner).values())
    members = Membership.objects.count()
    c = login(site_admin)
    resp = _post(c, owner, "free")
    assert "Nothing was removed" in visible_text(c.get(resp.url).content.decode())
    assert list(Club.objects.filter(owner=owner).values()) == before
    assert Membership.objects.count() == members


@pytest.mark.story("U377")
def test_badge_on_home_and_club_home(login, club, club_admin):
    club.owner = _owner()
    club.save()
    c = login(club_admin)
    assert "Plus plan" in visible_text(c.get(reverse("your_clubs")).content.decode())
    text = visible_text(c.get(reverse("club_home", args=[club.slug])).content.decode())
    assert "Plus plan" in text and "Olive" in text and "owner@example.com" not in text


@pytest.mark.story("U377")
def test_no_badge_for_sandbox_or_ownerless(login, club, club_admin):
    c = login(club_admin)
    assert "plan" not in visible_text(c.get(reverse("home")).content.decode()).replace("plans", "")
    club.owner = _owner()
    club.save()
    visitor = User.objects.create_user("v@example.com", password="pw")
    DemoSandbox.objects.create(club=club, visitor=visitor, slot=1, claimed_at=timezone.now())
    assert "Plus plan" not in visible_text(c.get(reverse("home")).content.decode())
    assert "Plus plan" not in visible_text(
        c.get(reverse("club_home", args=[club.slug])).content.decode()
    )


@pytest.mark.story("U377")
def test_home_query_count_flat_with_owners():
    def count(n):
        u = User.objects.create_user(f"u{n}@x.com", password="pw")
        owner = _owner(f"o{n}@x.com")
        for i in range(n):
            c = Club.objects.create(name=f"C{n}{i}", slug=f"c{n}{i}", owner=owner)
            Membership.objects.create(user=u, club=c)
        client = Client()
        client.force_login(u)
        client.get(reverse("your_clubs"))
        with CaptureQueriesContext(connection) as ctx:
            client.get(reverse("your_clubs"))
        return len(ctx)

    assert abs(count(1) - count(4)) <= 2


@pytest.mark.story("U376")
def test_links_for_superuser_only(login, site_admin, player):
    url = reverse("site_accounts")
    assert url in login(site_admin).get(reverse("home")).content.decode()
    assert url not in login(player).get(reverse("home")).content.decode()


@pytest.mark.story("U376")
def test_plan_label_is_visually_hidden(login, site_admin):
    """The plan label should be visually hidden but still name the select for screen readers."""
    target = _owner()
    c = login(site_admin)
    response = c.get(reverse("site_accounts"))
    soup = BeautifulSoup(response.content, "html.parser")
    # Find the label for the plan select by its for attribute
    label = soup.find("label", {"for": f"plan-{target.pk}"})
    assert label is not None, f"Plan label for user {target.email} not found"
    assert "visually-hidden" in label.get("class", ""), (
        "Plan label should have visually-hidden class"
    )
    assert f"Plan for {target.email}" in label.get_text(), "Label text should be 'Plan for <email>'"
    # The select, save button and hidden q should sit in one form.wm-inline-form
    form = label.find_parent("form")
    assert form is not None, "Label should be inside a form"
    assert "wm-inline-form" in form.get("class", ""), "Plan form should have wm-inline-form class"
    select = form.find("select", id=f"plan-{target.pk}")
    assert select is not None, "Plan select should be in the form"
    save_btn = form.find("button", type="submit")
    assert save_btn is not None, "Save button should be in the form"
    hidden_q = form.find("input", {"name": "q", "type": "hidden"})
    assert hidden_q is not None, "Hidden q field should be in the form"
    assert hidden_q.get("value") == "", "Hidden q should carry the search query"


@pytest.mark.story("U376")
def test_phone_summary_cell(login, site_admin):
    """The summary cell on phone should show email, name, and plan without overflow."""
    target = _owner()
    c = login(site_admin)
    response = c.get(reverse("site_accounts"))
    soup = BeautifulSoup(strip_tokens(response.content), "html.parser")
    # Find the summary cell (first td with class d-sm-none wm-req-summary)
    td = soup.find("td", class_="d-sm-none wm-req-summary")
    assert td is not None, "Summary cell not found"
    # Check email
    email_div = td.find("div", string=lambda s: s and len(s) > 0 and not s.startswith("{%"))
    email_text = email_div.get_text(strip=True) if email_div else ""
    assert email_text == target.email, "Email not shown in summary cell"
    # Check display name (target has display_name="Olive")
    name_div = td.find(
        "div", string=lambda s: s and len(s) > 0 and not s.startswith("{%") and s != email_text
    )
    name_text = name_div.get_text(strip=True) if name_div else ""
    assert name_text == target.display_name, "Display name should be shown in summary cell"
    # Check plan badge text - must be in a badge span
    badge_span = td.find("span", class_="wm-badge wm-badge--info")
    assert badge_span is not None, "Plan badge span not found in summary cell"
    badge_text = badge_span.get_text(strip=True)
    actual_plan_text = target.get_plan_display()
    assert actual_plan_text == badge_text, f"Plan text '{actual_plan_text}' not found in badge"
    # Verify desktop columns: Name, Plan, Clubs owned have wm-col-optional
    # and Clubs owned has num class; header has 6 th
    accounts_table = soup.find("table", class_="wm-data-table")
    assert accounts_table is not None, "Accounts table not found"
    all_th = accounts_table.find_all("th")
    assert len(all_th) == 6, f"Header should have 6 columns, got {len(all_th)}"
    # Check the row's cells
    row = td.find_parent("tr")
    assert row is not None, "Row not found"
    cells = row.find_all("td")
    # Cell 0: summary (d-sm-none wm-req-summary) - already checked
    # Cell 1: Email (d-none d-sm-table-cell)
    email_classes = cells[1].get("class", [])
    assert "d-none" in email_classes and "d-sm-table-cell" in email_classes, (
        "Email cell should have d-none d-sm-table-cell"
    )
    # Cell 2: Name (wm-col-optional)
    assert "wm-col-optional" in cells[2].get("class", []), "Name cell should have wm-col-optional"
    assert cells[2].get_text(strip=True) == target.display_name, (
        "Name cell should show display_name"
    )
    # Cell 3: Plan (wm-col-optional) with badge
    assert "wm-col-optional" in cells[3].get("class", []), "Plan cell should have wm-col-optional"
    plan_badge = cells[3].find("span", class_="wm-badge wm-badge--info")
    assert plan_badge is not None, "Plan cell should have badge"
    assert plan_badge.get_text(strip=True) == actual_plan_text, (
        "Plan cell badge should show plan text"
    )
    # Cell 4: Clubs owned (num wm-col-optional)
    clubs_classes = cells[4].get("class", [])
    assert "num" in clubs_classes, "Clubs owned cell should have num class"
    assert "wm-col-optional" in clubs_classes, "Clubs owned cell should have wm-col-optional"
    # Cell 5: Set plan form


@pytest.mark.story("U376")
def test_search_form_carries_q_in_rows(login, site_admin):
    """Search form: q value in input and each row's hidden q carries it."""
    c = login(site_admin)
    # Search for a non-existent email to get empty state
    resp = c.get(reverse("site_accounts"), {"q": "nobody-here@example.com"})
    soup = BeautifulSoup(strip_tokens(resp.content), "html.parser")
    # Check search input has the q value
    search_input = soup.find("input", {"id": "account-q"})
    assert search_input is not None, "Search input not found"
    assert search_input.get("value") == "nobody-here@example.com", (
        "Search input should carry q value"
    )
    # Check empty row message shows (no raw template tag)
    empty_text = visible_text(resp.content.decode())
    assert "No accounts match." in empty_text, "Empty message should show"
    assert "{%" not in empty_text, "Raw template tag should not appear"
    # Now search for an existing account
    _owner()
    resp = c.get(reverse("site_accounts"), {"q": "owner@"})
    soup = BeautifulSoup(strip_tokens(resp.content), "html.parser")
    # Check search input has the q value
    search_input = soup.find("input", {"id": "account-q"})
    assert search_input.get("value") == "owner@", "Search input should carry q value"
    # Check each row's hidden q carries the search query
    for form in soup.find_all("form", class_="wm-inline-form"):
        hidden_q = form.find("input", {"name": "q", "type": "hidden"})
        if hidden_q:  # Skip the search form itself
            assert hidden_q.get("value") == "owner@", "Row hidden q should carry search query"


@pytest.mark.story("U376")
def test_empty_search_shows_no_raw_tag(login, site_admin):
    """Search with no matches shows 'No accounts match.' without raw template tag."""
    c = login(site_admin)
    resp = c.get(reverse("site_accounts"), {"q": "nobody-here@example.com"})
    text = visible_text(resp.content.decode())
    assert "No accounts match." in text
    assert "{%" not in text


def _new_club(client, **over):
    data = {
        "name": "Club P",
        "admin_email": "owner@example.com",
        "admin_display_name": "Olive",
        "timezone": "UTC",
        "sign_in": "password",
    }
    data.update(over)
    return client.post(reverse("site_club_new"), data)


@pytest.mark.story("U1381")
def test_new_club_existing_owner_field_starts_at_their_plan(login, site_admin):
    owner = _owner()
    c = login(site_admin)
    r = _new_club(c, plan="free", confirm_existing="1")
    assert not Club.objects.exists()
    assert r.context["form"]["plan"].value() == "plus"
    assert r.context["plan_owner"] == owner
    r = _new_club(c, plan="plus", confirm_existing="1", confirm_plan="1")
    assert Club.objects.count() == 1
    owner.refresh_from_db()
    assert owner.plan == "plus"


@pytest.mark.story("U1381")
def test_new_club_changed_plan_changes_owner(login, site_admin):
    owner = _owner(plan=Plan.FREE)
    c = login(site_admin)
    _new_club(c, plan="max", confirm_existing="1")
    assert not Club.objects.exists()
    owner.refresh_from_db()
    assert owner.plan == "free"
    _new_club(c, plan="max", confirm_existing="1", confirm_plan="1")
    owner.refresh_from_db()
    assert owner.plan == "max"
    assert Club.objects.get().owner == owner


@pytest.mark.story("U1381")
def test_new_club_chosen_plan_counts_for_room_check(login, site_admin):
    owner = _owner(plan=Plan.FREE)
    Club.objects.create(name="Old", slug="old", owner=owner)
    _new_club(login(site_admin), plan="plus", confirm_existing="1", confirm_plan="1")
    assert Club.objects.filter(owner=owner).count() == 2
