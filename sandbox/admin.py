from django.contrib import admin

from sandbox.models import DemoIpClaim, DemoSandbox


@admin.register(DemoSandbox)
class DemoSandboxAdmin(admin.ModelAdmin):
    list_display = ("slot", "club", "claimed_at", "last_seen_at", "ended_at")
    list_filter = ("club",)
    autocomplete_fields = ["club", "visitor"]


@admin.register(DemoIpClaim)
class DemoIpClaimAdmin(admin.ModelAdmin):
    list_display = ("ip_hash", "created_at")
