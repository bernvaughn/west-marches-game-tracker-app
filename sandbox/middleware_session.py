class DemoSessionMiddleware:
    """Visitor session (child C4 fills this in). Pass-through for now."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)
