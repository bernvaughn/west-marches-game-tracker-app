class DemoAccessMiddleware:
    """Lockdown of risky pages (child C5 fills this in). Pass-through for now."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)
