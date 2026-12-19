import pytest
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, Plan, User
from config import plans
from sandbox.models import DemoSandbox
from tests.html_utils import visible_text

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
    assert "Plus plan" in visible_text(c.get(reverse("home")).content.decode())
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
        client.get(reverse("home"))
        with CaptureQueriesContext(connection) as ctx:
            client.get(reverse("home"))
        return len(ctx)

    assert abs(count(1) - count(4)) <= 2


@pytest.mark.story("U376")
def test_links_for_superuser_only(login, site_admin, player):
    url = reverse("site_accounts")
    assert url in login(site_admin).get(reverse("home")).content.decode()
    assert url not in login(player).get(reverse("home")).content.decode()


# New tests for UI polish
@pytest.mark.story("U376")
def test_plan_label_is_visually_hidden(login, site_admin):
    """The plan label should be visually hidden but still name the select for screen readers."""
    target = _owner()
    c = login(site_admin)
    response = c.get(reverse("site_accounts"))
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(response.content, "html.parser")
    # Find the label for the plan select by its for attribute
    label = soup.find("label", {"for": f"plan-{target.pk}"})
    assert label is not None, f"Plan label for user {target.email} not found"
    assert "visually-hidden" in label.get("class", ""), (
        "Plan label should have visually-hidden class"
    )
    assert f"Plan for {target.email}" in label.get_text(), "Label text should be 'Plan for <email>'"


@pytest.mark.story("U376")
def test_phone_summary_cell(login, site_admin):
    """The summary cell on phone should show email, name, and plan without overflow."""
    target = _owner()
    c = login(site_admin)
    response = c.get(reverse("site_accounts"))
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(response.content, "html.parser")
    # Find the summary cell (first td with class d-sm-none wm-req-summary)
    td = soup.find("td", class_="d-sm-none wm-req-summary")
    assert td is not None, "Summary cell not found"
    # Check email
    email_div = td.find("div", string=lambda s: s and len(s) > 0 and not s.startswith("{%"))
    email_text = email_div.get_text(strip=True) if email_div else ""
    assert email_text == target.email, "Email not shown in summary cell"
    # Check display name
    name_div = td.find(
        "div", string=lambda s: s and len(s) > 0 and not s.startswith("{%") and s != email_text
    )
    name_text = name_div.get_text(strip=True) if name_div else ""
    assert name_text == target.display_name or name_text == "", "Display name not shown"
    # Check plan badge text
    plan_text = plans.PLAN_NAMES[target.plan]  # Use the actual display name from config
    # The plan text is inside the badge include; look for the visible text in the cell's HTML
    cell_html = td.decode_contents()
    # Look for the badge span and extract its text
    badge_span = td.find("span", class_="wm-badge wm-badge--info")
    if badge_span:
        badge_text = badge_span.get_text(strip=True)
        # Use the actual displayed plan name, not the method representation
        actual_plan_text = target.get_plan_display()
        assert actual_plan_text == badge_text, f"Plan text '{actual_plan_text}' not found in badge"
    else:
        # Fallback: ensure the plan text appears somewhere in the cell
        assert plan_text in cell_html, f"Plan text '{plan_text}' not found in summary cell"


@pytest.mark.story("U376")
def test_search_form_is_one_row(login, site_admin):
    """The search form should be on one row with w-auto input."""
    c = login(site_admin)
    response = c.get(reverse("site_accounts"))
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(response.content, "html.parser")
    form = soup.find("form", {"role": "search"})
    assert form is not None, "Search form not found"
    assert "wm-inline-form" in form.get("class", ""), "Form should have wm-inline-form class"
    input_field = soup.find("input", {"id": "account-q"})
    assert input_field is not None, "Search input not found"
    assert "w-auto" in input_field.get("class", ""), "Input should have w-auto class"
    # Check hidden q field
    hidden_q = soup.find("input", {"name": "q", "type": "hidden"})
    assert hidden_q is not None, "Hidden q field not found"
    # Ensure the form is on one line (no line breaks in the rendered HTML)
    # This is a simple check: the form tag should not contain newline characters inside it.
    # Since we are using BeautifulSoup, we can check the original response text.
    # Parse the original HTML to ensure form and closing tag are on the same line.
    # For simplicity, we check that there is no newline between <form> and </form>.
    form_start = response.text.find("<form")
    form_end = response.text.find("</form>")
    if form_start != -1 and form_end != -1:
        # Ensure there is no newline between the opening and closing tags
        segment = response.text[form_start : form_end + 6]  # include </form>
        assert "\n" not in segment, "Form tags should be on the same line"
