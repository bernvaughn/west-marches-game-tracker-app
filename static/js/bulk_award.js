/**
 * Bulk award loot preview functionality.
 * Handles showing container item previews when an item is selected in the bulk award form.
 * Fetches preview from server on demand.
 * Uses delegated event listener so cloned/copied rows also work.
 */
(function () {
    'use strict';

    let lootUrl = '';
    const lootCache = new Map();

    function getConfig() {
        const el = document.getElementById('wm-bulk-award-config');
        if (el && !lootUrl) {
            try {
                const cfg = JSON.parse(el.textContent);
                lootUrl = cfg.lootUrl || '';
            } catch (e) {
                lootUrl = '';
            }
        }
        return lootUrl;
    }

    function buildLootUrl(itemId) {
        return lootUrl.replace(/\/0\/?$/, '/' + itemId + '/');
    }

    function showLootPreview(hiddenInput) {
        var row = hiddenInput.closest('.wm-item-row');
        var lootSlot = row ? row.querySelector('.wm-loot-slot') : null;
        if (!lootSlot) return;
        var itemId = hiddenInput.value;

        if (!itemId || !/^\d+$/.test(itemId)) {
            lootSlot.replaceChildren();
            lootSlot.hidden = true;
            return;
        }

        getConfig();
        if (!lootUrl) {
            lootSlot.replaceChildren();
            lootSlot.hidden = true;
            return;
        }

        // Race guard: remember which id this slot is for.
        lootSlot.dataset.lootFor = itemId;

        if (!lootCache.has(itemId)) {
            lootCache.set(
                itemId,
                fetch(buildLootUrl(itemId), {
                    credentials: 'same-origin',
                    headers: { 'X-Requested-With': 'fetch' }
                }).then(function (response) {
                    if (!response.ok) return '';
                    return response.text();
                }).catch(function () {
                    return '';
                })
            );
        }

        lootCache.get(itemId).then(function (text) {
            if (lootSlot.dataset.lootFor !== itemId) return; // stale
            if (text && text.trim()) {
                lootSlot.innerHTML = text;
                lootSlot.hidden = false;
            } else {
                lootSlot.replaceChildren();
                lootSlot.hidden = true;
            }
        });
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