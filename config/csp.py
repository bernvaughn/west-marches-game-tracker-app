from django.conf import settings


def csp_with(directive: str, *sources: str) -> dict[str, tuple[str, ...]]:
    """Extend one directive because Django's csp_override replaces the entire policy."""
    policy = {**settings.SECURE_CSP}
    policy[directive] = tuple(dict.fromkeys((*policy.get(directive, ()), *sources)))
    return policy
