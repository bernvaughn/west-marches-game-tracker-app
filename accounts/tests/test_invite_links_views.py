def test_textarea_rendering(link, login):
    """The invite link page should render the join URL in a readonly textarea, not an input."""
    r = login(link.created_by).get(url("links", link.club))
    assert r.status_code == 200
    html = r.content.decode()
    # Verify that the textarea with the correct id exists
    assert f'id="invite-link-{link.pk}"' in html
    # Ensure it is a textarea, not an input
    assert '<textarea' in html and 'type="text"' not in html
    # Ensure it is readonly
    assert 'readonly' in html