from datetime import timedelta

from sandbox import conf


def demo(request):
    if not conf.demo_mode():
        return {"DEMO_MODE": False, "demo_sandbox": None, "demo_ends_at": None}
    sandbox = getattr(request, "demo_sandbox", None)
    ends_at = None
    if sandbox is not None and sandbox.claimed_at is not None:
        ends_at = sandbox.claimed_at + timedelta(hours=conf.max_hours())
    return {
        "DEMO_MODE": True,
        "demo_sandbox": sandbox,
        "demo_ends_at": ends_at,
        "demo_idle_minutes": conf.idle_minutes(),
    }
