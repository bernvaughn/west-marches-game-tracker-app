def test_wm_field_error_class_no_block_or_invalid(client):
    """Elements with class wm-field-error must not have d-block or invalid-feedback classes."""
    # POST invalid data to cause form errors
    url = reverse('play_sessions:session_create', kwargs={'club_slug': 'demo'})
    response = client.post(url, data={
        'title': '',
        'date': '2020-01-01',
        'start_time': '19:00',
        'end_time': '18:00',  # end before start -> validation error
        'location': '',
        'notes': '',
    })
    assert response.status_code == 200

    soup = BeautifulSoup(response.content, 'html.parser')
    # Find all elements with class wm-field-error
    wm_field_errors = soup.find_all(class_='wm-field-error')
    assert wm_field_errors, "Expected at least one wm-field-error element (form errors should be shown)"

    for err in wm_field_errors:
        classes = err.get('class', [])
        assert 'd-block' not in classes, f"Element {err} has d-block class"
        assert 'invalid-feedback' not in classes, f"Element {err} has invalid-feedback class"