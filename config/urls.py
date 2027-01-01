from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from accounts import views as account_views
from config import views as config_views
from config.admin_site import use_site_login
from mail.urls import club_urls, public_urls
from play_sessions.urls import public_urlpatterns as play_sessions_public_urlpatterns

# Send the admin login to the normal sign-in page before admin.site.urls is read.
use_site_login(admin.site)

club_patterns = [
    path("", account_views.club_home, name="club_home"),
    path("accounts/", include("accounts.urls")),
    path("invites/", include("accounts.urls_invites")),
    path("characters/", include("player_characters.urls_characters")),
    path("characters/", include("character_build.urls")),
    path("characters/", include("character_ac.urls")),
    path("spells/", include("spells.urls")),
    path("play/", include("play_tracker.urls")),
    path("characters/", include("player_items.urls")),
    path("characters/", include("achievements.urls")),
    path("characters/", include("achievements.urls_year")),
    path("items/", include("items.urls")),
    path("shops/", include("shops.urls")),
    path("ledger/", include("ledger.urls")),
    path("economy/", include("ledger.urls_economy")),
    path("map/", include("map.urls")),
    path("quests/", include("quests.urls")),
    path("downtime/", include("downtime.urls")),
    path("wishlist/", include("wishlist.urls")),
    path("starting-equipment/", include("starting_equipment.urls")),
    path("pets/", include("pets.urls")),
    path("goals/", include("goals.urls")),
    path("options/spells/", include("spells.urls_admin")),
    path("options/", include("character_options.urls")),
    path("agent/", include("agent_access.urls")),
    path("mail/", include(club_urls)),
    path("sessions/", include("play_sessions.urls")),
    path("newsletter/", include("newsletter.urls")),
    path("", include("rewards.urls")),
]

urlpatterns = [
    path("demo/", include("sandbox.urls")),
    path("favicon.ico", config_views.favicon, name="favicon"),
    path("healthz", config_views.healthz, name="healthz"),
    path("", account_views.home, name="home"),
    path("clubs/", account_views.your_clubs, name="your_clubs"),
    path("", include("accounts.urls_site")),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path(
        "accounts/password_change/done/",
        auth_views.PasswordChangeDoneView.as_view(),
        name="password_change_done",
    ),
    path("admin/", admin.site.urls),
    path("", include("agent_access.urls_root")),
    path("mail/", include(public_urls)),
    path("sessions/", include((play_sessions_public_urlpatterns, "play_sessions_public"))),
    path("c/<slug:club_slug>/", include(club_patterns)),
]
