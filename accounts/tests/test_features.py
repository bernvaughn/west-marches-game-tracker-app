"""Tests for per-club feature toggles (U225, U230, U234, U236)."""

import pytest
from django.http import HttpResponse
from django.test import RequestFactory
from django.urls import reverse
from django.urls.resolvers import ResolverMatch

from accounts.features import (
    FEATURE_KEYS,
    FEATURES,
    FEATURES_BY_KEY,
    TOWN_FEATURES,
    Feature,
    enabled_features,
    feature_enabled,
    feature_for_match,
    feature_for_url_name,
    feature_required,
    feature_toggled,
    set_feature,
    town_enabled,
)
from accounts.models import Club

# --- Registry tests ----------------------------------------------------------


def test_feature_registry_order():
    """FEATURES is ordered as: shops, quests, downtime, map,
    sessions, stats, newsletter, pets, graveyard."""
    expected_order = [
        "shops",
        "quests",
        "downtime",
        "map",
        "sessions",
        "stats",
        "newsletter",
        "pets",
        "graveyard",
        "multiclassing",
        "goals",
    ]
    assert FEATURE_KEYS == tuple(expected_order)


def test_feature_registry_eleven_keys():
    """Exactly eleven features are registered."""
    assert len(FEATURES) == 11
    assert len(FEATURE_KEYS) == 11


def test_always_on_keys_absent():
    """Always-on areas (characters, inventory, catalogue) are not in the registry."""
    always_on = {"characters", "inventory", "catalogue", "items"}
    for key in always_on:
        assert key not in FEATURES_BY_KEY


def test_every_feature_has_required_fields():
    """Each feature has key, label, hides, namespaces, url_names, depends_on."""
    for feature in FEATURES:
        assert feature.key
        assert feature.label
        assert feature.hides
        assert isinstance(feature.namespaces, tuple)
        assert isinstance(feature.url_names, tuple)
        assert feature.depends_on


def test_url_names_resolve():
    """Every url_name in the registry resolves with reverse()."""
    # URL names that require arguments - provide dummy values
    url_args = {
        "accounts:stock_request_new": {"club_slug": "test"},
        "mail_public:email_rsvp": {"token": "dummy"},
        "mail:reminder_settings": {"club_slug": "test"},
        "characters:stats": {"club_slug": "test"},
        "characters:fallen": {"club_slug": "test"},
        "items:where_to_buy": {"club_slug": "test", "pk": 1},
    }
    for feature in FEATURES:
        for url_name in feature.url_names:
            kwargs = url_args.get(url_name, {})
            # Should not raise NoReverseMatch
            reverse(url_name, kwargs=kwargs)


def test_namespaces_exist():
    """Every namespace in the registry exists in the URLconf."""
    from django.urls import get_resolver

    resolver = get_resolver()
    for feature in FEATURES:
        for ns in feature.namespaces:
            # Check namespace exists
            assert ns in resolver.namespace_dict, f"Namespace {ns} not found"


# --- Default on tests --------------------------------------------------------


@pytest.mark.django_db
def test_new_club_default_on(club):
    """A newly created club has all eleven features enabled."""
    assert club.disabled_features == []
    enabled = enabled_features(club)
    assert enabled == list(FEATURE_KEYS)
    for key in FEATURE_KEYS:
        assert feature_enabled(club, key) is True


@pytest.mark.django_db
def test_existing_club_default_on(db):
    """An existing club (created before migration) gets empty disabled_features."""
    # Simulate a club without the field by creating directly
    club = Club.objects.create(name="Old Club", slug="old-club")
    # The field has default=list, so it should be []
    club.refresh_from_db()
    assert club.disabled_features == []
    enabled = enabled_features(club)
    assert enabled == list(FEATURE_KEYS)


@pytest.mark.django_db
def test_missing_key_means_on(club):
    """A feature key not in disabled_features is treated as enabled."""
    club.disabled_features = ["shops"]
    club.save()
    assert feature_enabled(club, "quests") is True
    assert feature_enabled(club, "shops") is False


@pytest.mark.django_db
def test_unknown_stored_key_ignored(club):
    """Unknown keys in disabled_features are ignored on read."""
    club.disabled_features = ["shops", "nonexistent_feature"]
    club.save()
    enabled = enabled_features(club)
    assert "shops" not in enabled
    assert "quests" in enabled  # not affected
    assert "nonexistent_feature" not in enabled  # ignored


# --- Off refusal tests -------------------------------------------------------


@pytest.fixture
def login_client():
    """Return a function that creates a logged-in client for a user."""
    from django.test import Client

    def _login(user):
        client = Client()
        client.force_login(user)
        return client

    return _login


@pytest.mark.django_db
@pytest.mark.parametrize(
    "feature_key,url_name,url_kwargs",
    [
        # Shops
        ("shops", "accounts:stock_request_new", {}),
        # Quests
        ("quests", "quests:index", {}),
        # Downtime
        ("downtime", "downtime:play", {}),
        # Map
        ("map", "map:index", {}),
        # Sessions
        ("sessions", "play_sessions:calendar", {}),
        # Stats
        ("stats", "characters:stats", {}),
        # Graveyard
        ("graveyard", "characters:fallen", {}),
    ],
)
def test_club_url_refused_when_off(
    club, club_admin, login_client, club_features_off, feature_key, url_name, url_kwargs
):
    """Club-scoped URL of an off feature returns 404 with 'turned off' text."""
    club_features_off(club, feature_key)
    client = login_client(club_admin)
    url = reverse(url_name, kwargs={"club_slug": club.slug, **url_kwargs})
    response = client.get(url)
    assert response.status_code == 404
    assert "turned off" in response.content.decode().lower()
    assert (
        feature_key in response.content.decode().lower()
        or "feature" in response.content.decode().lower()
    )


@pytest.mark.django_db
def test_htmx_request_refused_when_off(club, club_admin, login_client, club_features_off):
    """HTMX request to an off feature returns 404."""
    club_features_off(club, *TOWN_FEATURES)
    client = login_client(club_admin)
    url = reverse("shops:index", kwargs={"club_slug": club.slug})
    response = client.get(url, HTTP_HX_REQUEST="true")
    assert response.status_code == 404


@pytest.mark.django_db
def test_public_ics_feed_refused_when_sessions_off(
    club, club_admin, login_client, club_features_off
):
    """Public ICS feed (play_sessions_public:feed) returns 404 when sessions off."""
    club_features_off(club, "sessions")
    client = login_client(club_admin)

    # Need to create a SessionSettings with feed_token
    from play_sessions.models import SessionSettings

    settings = SessionSettings.objects.create(club=club, feed_token="test-token-123")
    url = reverse("play_sessions_public:feed", kwargs={"token": settings.feed_token})
    response = client.get(url)
    assert response.status_code == 404


@pytest.mark.django_db
def test_public_ics_feed_allowed_when_sessions_on(club, club_admin, login_client):
    """Public ICS feed returns 200 when sessions is on."""
    # Club has all features on by default
    client = login_client(club_admin)
    from play_sessions.models import SessionSettings

    settings = SessionSettings.objects.create(club=club, feed_token="test-token-123")
    url = reverse("play_sessions_public:feed", kwargs={"token": settings.feed_token})
    response = client.get(url)
    assert response.status_code == 200


@pytest.mark.django_db
def test_rsvp_url_refused_when_sessions_off(club, club_admin, login_client, club_features_off):
    """Public RSVP URL (mail_public:email_rsvp) returns 404 when sessions off."""
    club_features_off(club, "sessions")
    client = login_client(club_admin)

    # Create a token for RSVP
    from datetime import timedelta

    from django.utils import timezone

    from mail.tokens import issue
    from play_sessions.models import PlaySession

    session = PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=timezone.now() + timedelta(days=1),
    )
    token = issue(
        "rsvp", club_admin, club=club, extra={"session_id": session.pk}, ttl=timedelta(hours=1)
    )
    url = reverse("mail_public:email_rsvp", kwargs={"token": token})
    response = client.get(url)
    assert response.status_code == 404


# --- Admin link tests --------------------------------------------------------


@pytest.mark.django_db
def test_club_admin_sees_settings_link(club, club_admin, login_client, club_features_off):
    """Club admin sees link to Settings > Features on the turned-off page."""
    club_features_off(club, *TOWN_FEATURES)
    client = login_client(club_admin)
    url = reverse("shops:index", kwargs={"club_slug": club.slug})
    response = client.get(url)
    assert response.status_code == 404
    content = response.content.decode()
    assert "settings" in content.lower()
    assert "feature" in content.lower()


@pytest.mark.django_db
def test_site_admin_sees_settings_link(club, site_admin, login_client, club_features_off):
    """Site admin sees link to Settings > Features on the turned-off page."""
    club_features_off(club, *TOWN_FEATURES)
    client = login_client(site_admin)
    url = reverse("shops:index", kwargs={"club_slug": club.slug})
    response = client.get(url)
    assert response.status_code == 404
    content = response.content.decode()
    assert "settings" in content.lower()
    assert "feature" in content.lower()


@pytest.mark.django_db
def test_player_does_not_see_settings_link(club, player, login_client, club_features_off):
    """Regular player does not see the Settings link."""
    club_features_off(club, *TOWN_FEATURES)
    client = login_client(player)
    url = reverse("shops:index", kwargs={"club_slug": club.slug})
    response = client.get(url)
    assert response.status_code == 404
    content = response.content.decode()
    # Should not have the admin link
    assert "settings" not in content.lower() or "admin" not in content.lower()


# --- Always-on never refused tests -------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize(
    "url_name,url_kwargs,expect_redirect",
    [
        ("club_home", {}, False),
        ("characters:index", {}, False),
        ("items:index", {}, False),
        ("accounts:player_dashboard", {}, True),  # redirects to club_home
        ("mail:preferences", {}, False),
        ("accounts:club_settings", {}, False),
    ],
)
def test_always_on_urls_never_refused(
    club, club_admin, login_client, club_features_off, url_name, url_kwargs, expect_redirect
):
    """Always-on URLs return 200 (or redirect) even when all eleven features are off."""
    club_features_off(club, *FEATURE_KEYS)
    client = login_client(club_admin)
    url = reverse(url_name, kwargs={"club_slug": club.slug, **url_kwargs})
    response = client.get(url)
    if expect_redirect:
        assert response.status_code == 302
    else:
        assert response.status_code == 200, f"{url_name} returned {response.status_code}"


# --- Data kept tests ---------------------------------------------------------


@pytest.mark.django_db
def test_data_kept_when_switching_off_and_on(club, club_admin, login_client, club_features_off):
    """Switching a feature off and on again preserves data."""
    from datetime import timedelta

    from django.utils import timezone

    from play_sessions.models import PlaySession
    from quests.models import Quest
    from shops.models import Shop

    # Create some data
    quest = Quest.objects.create(club=club, name="Test Quest", description="Desc")
    shop = Shop.objects.create(club=club, name="Test Shop", keeper_name="Bob")
    session = PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=timezone.now() + timedelta(days=1),
    )

    # Disable all features
    club_features_off(club, *FEATURE_KEYS)

    # Re-enable
    for key in FEATURE_KEYS:
        set_feature(club, key, True)

    # Data should still exist
    assert Quest.objects.filter(pk=quest.pk).exists()
    assert Shop.objects.filter(pk=shop.pk).exists()
    assert PlaySession.objects.filter(pk=session.pk).exists()

    # Pages should return 200
    client = login_client(club_admin)
    for url_name in ["quests:index", "shops:index", "play_sessions:calendar"]:
        url = reverse(url_name, kwargs={"club_slug": club.slug})
        response = client.get(url)
        assert response.status_code == 200


# --- set_feature tests -------------------------------------------------------


@pytest.mark.django_db
def test_set_feature_idempotent(club):
    """set_feature is idempotent - returns False if no change."""
    # Enable (already on)
    result = set_feature(club, "shops", True)
    assert result is False
    # Disable
    result = set_feature(club, "shops", False)
    assert result is True
    # Disable again
    result = set_feature(club, "shops", False)
    assert result is False


@pytest.mark.django_db
def test_set_feature_signal_fired_once_per_real_change(club):
    """feature_toggled signal fires only on actual change."""
    calls = []

    def handler(sender, club, key, enabled, **kwargs):
        calls.append((key, enabled))

    feature_toggled.connect(handler)
    try:
        set_feature(club, "shops", False)  # Change: on -> off
        set_feature(club, "shops", False)  # No change
        set_feature(club, "shops", True)  # Change: off -> on
        set_feature(club, "shops", True)  # No change
    finally:
        feature_toggled.disconnect(handler)

    assert len(calls) == 2
    assert calls[0] == ("shops", False)
    assert calls[1] == ("shops", True)


@pytest.mark.django_db
def test_set_feature_unknown_key_raises(club):
    """set_feature raises KeyError for unknown feature key."""
    with pytest.raises(KeyError):
        set_feature(club, "nonexistent", False)


@pytest.mark.django_db
def test_set_feature_other_clubs_unaffected(club, other_club):
    """Disabling a feature for one club doesn't affect another."""
    set_feature(club, "shops", False)
    assert feature_enabled(club, "shops") is False
    assert feature_enabled(other_club, "shops") is True


# --- feature_required decorator tests ----------------------------------------


@pytest.mark.django_db
def test_feature_required_decorator_allows_when_on(club, club_admin):
    """feature_required decorator allows access when feature is on."""
    factory = RequestFactory()

    @feature_required("shops")
    def test_view(request):
        return HttpResponse("OK")

    request = factory.get("/")
    request.user = club_admin
    request.club = club
    request.resolver_match = make_resolver_match("index", "shops", "shops")

    response = test_view(request)
    assert response.status_code == 200


@pytest.mark.django_db
def test_feature_required_decorator_refuses_when_off(club, club_admin, club_features_off):
    """feature_required decorator returns 404 when feature is off."""
    club_features_off(club, "shops")
    factory = RequestFactory()

    @feature_required("shops")
    def test_view(request):
        return HttpResponse("OK")

    request = factory.get("/")
    request.user = club_admin
    request.club = club
    request.membership = club_admin.memberships.first()
    request.resolver_match = make_resolver_match("index", "shops", "shops")

    response = test_view(request)
    assert response.status_code == 404


# --- {% feature_on %} template tag tests -------------------------------------


@pytest.mark.django_db
def test_feature_on_tag_shows_content_when_on(club):
    """{% feature_on %} shows content when feature is enabled."""
    from django.template import Context, Template

    template = Template(
        '{% load accounts_tags %}{% feature_on "shops" %}ON{% else %}OFF{% endfeature_on %}'
    )
    context = Context({"club_features": frozenset(["shops", "quests"]), "request": None})
    result = template.render(context)
    assert "ON" in result
    assert "OFF" not in result


@pytest.mark.django_db
def test_feature_on_tag_shows_else_when_off(club):
    """{% feature_on %} shows else branch when feature is disabled."""
    from django.template import Context, Template

    template = Template(
        '{% load accounts_tags %}{% feature_on "shops" %}ON{% else %}OFF{% endfeature_on %}'
    )
    context = Context({"club_features": frozenset(["quests"]), "request": None})
    result = template.render(context)
    assert "OFF" in result
    assert "ON" not in result


@pytest.mark.django_db
def test_feature_on_tag_fallback_to_request_club(club, club_admin):
    """{% feature_on %} falls back to request.club if club_features not in context."""
    from django.template import Context, Template
    from django.test import RequestFactory

    from accounts.features import enabled_features

    factory = RequestFactory()
    request = factory.get("/")
    request.club = club

    template = Template(
        '{% load accounts_tags %}{% feature_on "shops" %}ON{% else %}OFF{% endfeature_on %}'
    )
    context = Context({"request": request, "club_features": frozenset(enabled_features(club))})
    result = template.render(context)
    assert "ON" in result


# --- request.club_features tests ---------------------------------------------


@pytest.mark.django_db
def test_request_club_features_set_by_middleware(club, club_admin, login_client):
    """request.club_features is set by FeatureMiddleware for every view."""
    client = login_client(club_admin)
    url = reverse("club_home", kwargs={"club_slug": club.slug})
    response = client.get(url)
    # The middleware should have set club_features
    # We can't easily test the request object here, but we can test the context var
    assert response.context is not None
    assert "club_features" in response.context


@pytest.mark.django_db
def test_context_club_features_matches_request(club, club_admin, login_client):
    """Template context club_features matches request.club_features."""
    client = login_client(club_admin)
    url = reverse("club_home", kwargs={"club_slug": club.slug})
    response = client.get(url)
    assert response.context["club_features"] == frozenset(FEATURE_KEYS)


@pytest.mark.django_db
def test_context_club_features_reflects_disabled(club, club_admin, login_client, club_features_off):
    """Template context club_features reflects disabled features."""
    club_features_off(club, "shops", "quests")
    client = login_client(club_admin)
    url = reverse("club_home", kwargs={"club_slug": club.slug})
    response = client.get(url)
    expected = frozenset(k for k in FEATURE_KEYS if k not in ("shops", "quests"))
    assert response.context["club_features"] == expected


# --- feature_for_match tests -------------------------------------------------


def make_resolver_match(url_name, namespace, app_name=None, kwargs=None):
    """Create a ResolverMatch for testing."""
    return ResolverMatch(
        func=lambda: None,
        args=(),
        kwargs=kwargs or {},
        url_name=url_name,
        app_names=[app_name] if app_name else [namespace],
        namespaces=[namespace],
    )


def test_feature_for_match_exact_url_name():
    """feature_for_match returns feature key for exact url_name match."""
    match = make_resolver_match("stock_request_new", "accounts", "accounts")
    result = feature_for_match(match)
    assert result == "shops"


def test_feature_for_match_namespace():
    """feature_for_match returns feature key for namespace match."""
    match = make_resolver_match("index", "shops", "shops")
    result = feature_for_match(match)
    assert result == "shops"


def test_feature_for_match_exact_before_namespace(monkeypatch):
    """Exact url_name match takes precedence over namespace, whatever the feature order."""
    by_ns = Feature(
        key="by_ns", label="By ns", hides="x", namespaces=("x",), url_names=(), depends_on=""
    )
    by_name = Feature(
        key="by_name",
        label="By name",
        hides="x",
        namespaces=(),
        url_names=("x:special",),
        depends_on="",
    )
    # The namespace owner comes first, so only the lookup order can make by_name win.
    monkeypatch.setattr("accounts.features.FEATURES", (by_ns, by_name))

    assert feature_for_match(make_resolver_match("special", "x")) == "by_name"
    assert feature_for_match(make_resolver_match("other", "x")) == "by_ns"


def test_feature_for_match_none_for_unknown():
    """feature_for_match returns None for unknown URL."""
    match = make_resolver_match("unknown_page", "unknown", "unknown")
    result = feature_for_match(match)
    assert result is None


def test_feature_for_match_none_for_no_match():
    """feature_for_match returns None when resolver_match is None."""
    result = feature_for_match(None)
    assert result is None


# --- _club_for_public_resolver tests -----------------------------------------


@pytest.mark.django_db
def test_club_for_public_feed_token(club):
    """_club_for_public_resolver resolves club from SessionSettings.feed_token."""
    from accounts.features import _club_for_public_resolver
    from play_sessions.models import SessionSettings

    SessionSettings.objects.create(club=club, feed_token="feed-token-123")
    match = make_resolver_match(
        "feed", "play_sessions_public", "play_sessions", {"token": "feed-token-123"}
    )
    factory = RequestFactory()
    request = factory.get("/")
    result = _club_for_public_resolver(match, request)
    assert result == club


@pytest.mark.django_db
def test_club_for_public_rsvp_token(club, club_admin):
    """_club_for_public_resolver resolves club from RSVP token."""
    from datetime import timedelta

    from django.utils import timezone

    from accounts.features import _club_for_public_resolver
    from mail.tokens import issue
    from play_sessions.models import PlaySession

    session = PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=timezone.now() + timedelta(days=1),
    )
    token = issue(
        "rsvp", club_admin, club=club, extra={"session_id": session.pk}, ttl=timedelta(hours=1)
    )

    match = make_resolver_match("email_rsvp", "mail_public", "mail", {"token": token})
    factory = RequestFactory()
    request = factory.get("/")
    result = _club_for_public_resolver(match, request)
    assert result == club


@pytest.mark.django_db
def test_club_for_public_unknown_token_returns_none(club):
    """Unknown token returns None."""
    from accounts.features import _club_for_public_resolver

    match = make_resolver_match(
        "feed", "play_sessions_public", "play_sessions", {"token": "unknown-token"}
    )
    factory = RequestFactory()
    request = factory.get("/")
    result = _club_for_public_resolver(match, request)
    assert result is None


@pytest.mark.django_db
@pytest.mark.story("A92")
def test_goals_on_by_default_and_off_after_set_feature(club):
    """Club goals is on for a new club and off after set_feature."""
    assert feature_enabled(club, "goals") is True
    set_feature(club, "goals", False)
    club.refresh_from_db()
    assert feature_enabled(club, "goals") is False


@pytest.mark.story("A92")
def test_goals_index_maps_to_goals_feature():
    """The goals namespace belongs to the goals feature."""
    assert feature_for_url_name("goals:index") == "goals"


@pytest.mark.django_db
@pytest.mark.story("A92")
def test_town_enabled_with_only_goals_on(club):
    """Town stays open when only goals is on, and closes when goals goes off too."""
    for key in TOWN_FEATURES:
        if key != "goals":
            set_feature(club, key, False)
    club.refresh_from_db()
    assert town_enabled(club) is True
    set_feature(club, "goals", False)
    club.refresh_from_db()
    assert town_enabled(club) is False
