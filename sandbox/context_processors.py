from sandbox.conf import demo_mode


def demo(request):
    return {"DEMO_MODE": demo_mode(), "demo_sandbox": getattr(request, "demo_sandbox", None)}
