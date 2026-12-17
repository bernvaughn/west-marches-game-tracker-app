"""Keyboard navigation for the review inbox.

This script handles keyboard navigation for the review inbox page.
It listens for keydown events and performs actions based on the keys pressed.
"""

import { jQuery } from 'jquery'

document.addEventListener('DOMContentLoaded', function () {
    // Wait for the DOM to be ready
    const $ = jQuery;

    // Track the currently selected row
    let selectedRow = null;

    // Listen for keydown events in the capture phase
    window.addEventListener('keydown', function (e) {
        // Skip if modifier keys are pressed or if we're in an IME composition
        if (e.ctrlKey || e.metaKey || e.altKey || e.ime) {
            return;
        }

        // Skip if focus is in an input, textarea, select, or contenteditable
        const target = e.target;
        if (target && (target.tagName === 'INPUT' || 
                      target.tagName === 'TEXTAREA' || 
                      target.tagName === 'SELECT' || 
                      (target.contentEditable !== 'false' && target.contentEditable !== 'inherit'))) {
            // Special case: in #inbox-reason, Escape blurs the box
            if (e.key === 'Escape' && $('#inbox-reason').is(':focus')) {
                $('#inbox-reason').blur();
                return;
            }
            return;
        }

        // Handle arrow keys for navigation
        if (e.key === 'ArrowDown' || e.key === 'j') {
            e.preventDefault();
            moveSelection(1);
        } else if (e.key === 'ArrowUp' || e.key === 'k') {
            e.preventDefault();
            moveSelection(-1);
        } else if (e.key === 'Enter' && $('#inbox-reason').is(':focus')) {
            // Submit reject form
            $('#inbox-reason').closest('form').submit();
        } else if (e.key === 'o') {
            // Open the selected row
            if (selectedRow) {
                window.location.href = selectedRow.href;
            }
        } else if (e.key === 'a' || e.key === 'A') {
            // Approve the selected row
            if (selectedRow) {
                submitAction('approve');
            } else {
                // Show hint if no row is selected
                $('#inbox-hint').text('Select a row first (j/k) to approve');
            }
        } else if (e.key === 'r' || e.key === 'R') {
            // Focus the reason box
            if (selectedRow) {
                $('#inbox-reason').focus();
            } else {
                $('#inbox-hint').text('Select a row first (j/k) to reject');
            }
        } else if (e.key === 'Escape') {
            // Leave reason box if focused
            if ($('#inbox-reason').is(':focus')) {
                $('#inbox-reason').blur();
            }
        }
    }, true); // capture phase

    function moveSelection(delta) {
        const rows = $('.list-group-item[data-inbox-row]');
        if (rows.length === 0) return;

        let index = -1;
        rows.each(function (i, row) {
            if (selectedRow === row) {
                index = i;
            }
        });

        index += delta;
        if (index < 0) index = 0;
        if (index >= rows.length) index = rows.length - 1;

        selectedRow = rows.eq(index)[0];
        rows.removeClass('active');
        $(selectedRow).addClass('active');
        $(selectedRow).attr('aria-current', 'true');

        // Scroll the selected row into view
        selectedRow.scrollIntoView({ behavior: 'smooth', block: 'center' });

        // Load preview
        loadPreview(selectedRow);
    }

    function loadPreview(row) {
        const previewUrl = $(row).data('preview-url');
        if (previewUrl) {
            $.ajax({
                url: previewUrl,
                success: function (data) {
                    $('#inbox-preview').html(data);
                },
                error: function () {
                    $('#inbox-preview').html('<div class="alert alert-danger">Error loading preview</div>');
                }
            });
        } else {
            $('#inbox-preview').html('<div class="alert alert-info">No preview available</div>');
        }
    }

    function submitAction(action) {
        const row = selectedRow;
        if (!row) return;

        const form = $(row).closest('form') || $('#inbox-approve');
        if (action === 'approve') {
            form.submit();
        } else if (action === 'reject') {
            // Ensure reason is filled
            if (!$('#inbox-reason').val().trim()) {
                $('#inbox-hint').text('Please enter a reason for rejection');
                return;
            }
            form.submit();
        }
    }

    // Initialize: select the first row on load
    $(document).ready(function () {
        const firstRow = $('.list-group-item[data-inbox-row]').first();
        if (firstRow.length) {
            selectedRow = firstRow[0];
            $(selectedRow).addClass('active');
            $(selectedRow).attr('aria-current', 'true');
            loadPreview(selectedRow);
        }
    });
});