import pytest

from agent_access.models import ProposedChange, ProposedItem
from items.models import Item
from tests.html_utils import visible_text

pytestmark = [pytest.mark.story("A5"), pytest.mark.django_db]


def url(club, name, pk=None):
    from django.urls import reverse

    kw = {"club_slug": club.slug}
    if pk:
        kw["pk"] = pk
    return reverse(f"agent_access:{name}", kwargs=kw)


def make(club, **kw):
    kw.setdefault("name", "Gem")
    return ProposedItem.objects.create(club=club, **kw)


def test_propose_creates_pending(call, gm_connection, club):
    conn, secret = gm_connection
    before = Item.objects.count()
    err, res = call(secret, "propose_item", name=" Moon Gem ", value_cp=50)
    assert not err
    data = res["structuredContent"]
    p = ProposedChange.objects.get()
    assert data["created"] is True and data["status"] == "pending"
    assert data["proposed_change_id"] == p.pk
    assert p.connection == conn and p.kind == "item_create"
    assert p.payload["name"] == "Moon Gem" and p.payload["value_cp"] == 50
    assert Item.objects.count() == before
    assert data["review_url"] == f"http://testserver/c/{club.slug}/agent/proposed-changes/{p.pk}/"


def test_duplicate_active_item_refused(call, gm_connection, item):
    _, secret = gm_connection
    err, res = call(secret, "propose_item", name="rope")
    assert err and f"item_id={item.pk}" in res["content"][0]["text"]
    assert not ProposedChange.objects.exists()
    item.retired = True
    item.save()
    err, _ = call(secret, "propose_item", name="rope")
    assert not err


def test_duplicate_pending_returned(call, gm_connection):
    _, secret = gm_connection
    _, a = call(secret, "propose_item", name="Gem")
    _, b = call(secret, "propose_item", name="GEM", description="x")
    assert b["structuredContent"]["created"] is False
    assert (
        b["structuredContent"]["proposed_change_id"] == a["structuredContent"]["proposed_change_id"]
    )
    assert ProposedChange.objects.count() == 1


@pytest.mark.parametrize(
    "args", [{"name": "  "}, {"name": "x" * 201}, {"name": "a", "value_cp": -1}]
)
def test_validation(call, gm_connection, args):
    err, _ = call(gm_connection[1], "propose_item", **args)
    assert err
    assert not ProposedChange.objects.exists()


def test_list_scoped_and_filtered(call, gm_connection, other_club_gm_connection, club, other_club):
    make(club, name="A")
    make(club, name="B", status="rejected")
    make(other_club, name="Z")
    _, res = call(gm_connection[1], "list_proposed_items")
    assert [p["name"] for p in res["structuredContent"]["proposed_items"]] == ["A"]
    _, res = call(gm_connection[1], "list_proposed_items", status="all")
    assert len(res["structuredContent"]["proposed_items"]) == 2
    _, res = call(gm_connection[1], "list_proposed_items", status="rejected")
    assert [p["name"] for p in res["structuredContent"]["proposed_items"]] == ["B"]
    err, _ = call(gm_connection[1], "list_proposed_items", status="bogus")
    assert err
    _, res = call(other_club_gm_connection[1], "list_proposed_items")
    assert [p["name"] for p in res["structuredContent"]["proposed_items"]] == ["Z"]


def test_pages_permissions(login, club, club_admin, game_master, player):
    p = make(club)
    c = login(club_admin)
    assert c.get(url(club, "proposed_items")).status_code == 200
    assert c.get(url(club, "proposed_item_detail", p.pk)).status_code == 200
    c = login(game_master)
    assert c.get(url(club, "proposed_items")).status_code == 403
    assert c.get(url(club, "proposed_item_detail", p.pk)).status_code == 403
    c = login(player)
    assert c.get(url(club, "proposed_items")).status_code == 403
    assert c.get(url(club, "proposed_item_detail", p.pk)).status_code == 403
    assert c.post(url(club, "proposed_item_approve", p.pk)).status_code == 403
    assert c.post(url(club, "proposed_item_reject", p.pk)).status_code == 403
    p.refresh_from_db()
    assert p.status == "pending" and not Item.objects.filter(name="Gem").exists()


def edited(**kw):
    data = {
        "name": "Moon Gem",
        "description": "d",
        "tags": "glows",
        "details": "x",
        "value_pp": "",
        "value_gp": "2",
        "value_sp": "",
        "value_cp": "5",
    }
    data.update(kw)
    return data


@pytest.mark.parametrize("who", ["club_admin"])
def test_approve_creates_one_item(login, club, request, who):
    p = make(club)
    c = login(request.getfixturevalue(who))
    u = url(club, "proposed_item_approve", p.pk)
    assert c.post(u, edited()).status_code == 302
    assert c.post(u, edited()).status_code == 302
    p.refresh_from_db()
    item = Item.objects.get(name="Moon Gem")
    assert p.status == "approved" and p.approved_item == item
    assert (item.club, item.value_cp) == (club, 205)
    assert [t.name for t in item.tags.all()] == ["glows"]


def test_approve_name_clash(login, club, club_admin, item):
    p = make(club)
    r = login(club_admin).post(url(club, "proposed_item_approve", p.pk), edited(name="rope"))
    assert r.status_code == 200
    assert Item.objects.count() == 1
    p.refresh_from_db()
    assert p.status == "pending"


def test_save_changes(login, club, club_admin):
    p = make(club)
    r = login(club_admin).post(url(club, "proposed_item_detail", p.pk), edited())
    assert r.status_code == 302
    p.refresh_from_db()
    assert (p.name, p.value_cp, p.status) == ("Moon Gem", 205, "pending")
    assert not Item.objects.exists()


def test_reject(login, club, club_admin):
    p = make(club)
    c = login(club_admin)
    assert c.post(url(club, "proposed_item_reject", p.pk)).status_code == 302
    p.refresh_from_db()
    assert p.status == "rejected"
    c.post(url(club, "proposed_item_approve", p.pk), edited())
    p.refresh_from_db()
    assert p.status == "rejected" and not Item.objects.exists()


def test_other_club_404(login, club, other_club, club_admin):
    p = make(other_club)
    c = login(club_admin)
    assert c.get(url(club, "proposed_item_detail", p.pk)).status_code == 404
    assert c.post(url(club, "proposed_item_approve", p.pk), edited()).status_code == 404
    assert c.post(url(club, "proposed_item_reject", p.pk)).status_code == 404
    assert "Gem" not in visible_text(c.get(url(club, "proposed_items")))
    p.refresh_from_db()
    assert p.status == "pending" and not Item.objects.exists()


def test_escaped(login, club, club_admin):
    p = make(club, name="<script>x</script>", description="<b>y</b>")
    c = login(club_admin)
    for u in (url(club, "proposed_items"), url(club, "proposed_item_detail", p.pk)):
        body = c.get(u).content.decode()
        assert "<script>x" not in body and "&lt;script&gt;" in body


def _migration_helper():
    import importlib

    return importlib.import_module("agent_access.migrations.0011_proposeditem_tags").proposal_tags


@pytest.mark.story("A73")
def test_migration_proposal_tags():
    proposal_tags = _migration_helper()
    assert proposal_tags("", "d") == ([], "d")
    assert proposal_tags("glows, Cold", "d") == (["glows", "Cold"], "d")
    tags, desc = proposal_tags("Thrown (range 20/60)", "Base")
    assert tags == ["Thrown"] and desc == "Base\n\nrange 20/60"
    long = "x" * 41
    tags, desc = proposal_tags(long, "")
    assert long not in tags and long in desc
    assert proposal_tags("Fire, fire", "") == (["Fire"], "")


@pytest.mark.story("A73")
def test_edit_stores_tags(login, club, club_admin):
    from items.models import ItemTag

    ItemTag.objects.create(club=club, name="Cold")
    p = make(club)
    c = login(club_admin)
    r = c.post(url(club, "proposed_item_detail", p.pk), edited(tags="Fire, fire, cold"))
    assert r.status_code == 302
    p.refresh_from_db()
    assert p.tags == ["Fire", "Cold"]


@pytest.mark.story("A73")
def test_edit_rejects_retired_and_long_tags(login, club, club_admin):
    from items.models import ItemTag

    ItemTag.objects.create(club=club, name="Old", retired=True)
    p = make(club)
    c = login(club_admin)
    for bad in ("Old", "x" * 41):
        r = c.post(url(club, "proposed_item_detail", p.pk), edited(tags=bad))
        assert r.status_code == 200
        assert "tags" in r.context["form"].errors


@pytest.mark.story("A73")
def test_detail_marks_new_tags(login, club, club_admin):
    from items.models import ItemTag

    ItemTag.objects.create(club=club, name="Cold")
    p = make(club, tags=["Cold", "Zzz"])
    r = login(club_admin).get(url(club, "proposed_item_detail", p.pk))
    rows = {row["name"]: row["new"] for row in r.context["tag_rows"]}
    assert rows == {"Cold": False, "Zzz": True}
    assert ItemTag.objects.filter(club=club).count() == 1


@pytest.mark.story("A73")
def test_approve_creates_missing_tags_once(login, club, club_admin):
    from items.models import ItemTag

    ItemTag.objects.create(club=club, name="Cold")
    p = make(club)
    c = login(club_admin)
    u = url(club, "proposed_item_approve", p.pk)
    assert c.post(u, edited(tags="Zzz, cold")).status_code == 302
    assert c.post(u, edited(tags="Zzz, cold")).status_code == 302
    assert ItemTag.objects.filter(club=club).count() == 2
    item = Item.objects.get(name="Moon Gem")
    assert sorted(t.name for t in item.tags.all()) == ["Cold", "Zzz"]


@pytest.mark.story("A73")
def test_mcp_list_proposed_items_returns_tags(call, gm_connection, club):
    _, secret = gm_connection
    make(club, tags=["glows"])
    err, res = call(secret, "list_proposed_items")
    assert not err
    row = res["structuredContent"]["proposed_items"][0]
    assert row["tags"] == ["glows"] and "traits" not in row
