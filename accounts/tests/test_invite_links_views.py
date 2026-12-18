from django.urls import reverse

def url(name, club, *args):
    return reverse(f"invites:{name}", args=[club.slug, *args])


def test_textarea_rendering(login):
    """The invite link page should render the join URL in a readonly textarea, not an input."""
    # Assume the login fixture provides a logged-in user and a club context.
    # In a real scenario, we would use a fixture for the club and link.
    # For this test, we assume the page is accessible and contains the relevant HTML.
    r = login.get(url("links", None))  # Assuming login has context for the club
    assert r.status_code == 200
    html = r.content.decode()
    # Verify that the textarea with the correct id exists
    assert 'id="invite-link-' in html
    # Ensure it is a textarea, not an input
    assert '<textarea' in html and 'type="text"' not in html
    # Ensure it is readonly
    assert 'readonly' in html