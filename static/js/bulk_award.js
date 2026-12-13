/**
 * Bulk award loot preview functionality.
 * Handles showing container item previews when an item is selected in the bulk award form.
 * Uses delegated event listener so cloned/copied rows also work.
 */
(function () {
    'use strict';

    function showLootPreview(hiddenInput) {
        var row = hiddenInput.closest('.wm-item-row');
        var lootSlot = row ? row.querySelector('.wm-loot-slot') : null;
        if (!lootSlot) return;
        var itemId = hiddenInput.value;
        var template = itemId ? document.getElementById('loot-preview-' + itemId) : null;
        if (template) {
            lootSlot.replaceChildren(template.content.cloneNode(true));
            lootSlot.hidden = false;
        } else {
            lootSlot.replaceChildren();
            lootSlot.hidden = true;
        }
    }

    // Show a character's coins and items only while that character is ticked.
    // Sections render visible so the form works without JavaScript.
    function syncSections() {
        document.querySelectorAll('input[name="characters"][data-wm-toggle]').forEach(function (box) {
            var target = document.querySelector(box.dataset.wmToggle);
            if (target) target.classList.toggle('d-none', !box.checked);
        });
    }
    syncSections();
    // "Select all" / "Clear" (check_all.js) set .checked without a change event,
    // so re-sync after clicks as well.
    document.addEventListener('change', syncSections);
    document.addEventListener('click', syncSections);

    // Delegated listener for the picker widget's hidden input change event
    document.addEventListener('change', function (e) {
        var hidden = e.target.closest('input[type="hidden"][name$="-item_id"]');
        if (hidden) {
            showLootPreview(hidden);
        }
    });
})();