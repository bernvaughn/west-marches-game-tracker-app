/**
 * Loot row tools for the bulk award form.
 * - "Add item" appends an item row to one character (no limit in the UI).
 * - "Copy this loot to all picked characters" copies coins and item rows
 *   from one character to every other ticked character.
 * Without JavaScript the buttons stay hidden and the form keeps its 3 rows.
 */
(function () {
    'use strict';

    // Matches the formset index in names/ids, e.g. "items_5-2-item".
    var indexRe = /-(\d+)-/;

    function charPk(section) {
        return section.dataset.charPk;
    }

    function totalFormsInput(section) {
        return document.getElementById('id_items_' + charPk(section) + '-TOTAL_FORMS');
    }

    function rowsContainer(section) {
        return section.querySelector('.wm-item-rows');
    }

    function itemRows(section) {
        return rowsContainer(section).querySelectorAll('.wm-item-row');
    }

    function coinsInputs(section) {
        var pk = charPk(section);
        var base = 'award_' + pk + '-coins_';
        return section.querySelectorAll('input[name^="' + base + '"]');
    }

    function field(row, suffix) {
        return row.querySelector('input[name$="-' + suffix + '"]');
    }

    function pickerWidget(row) {
        return row.querySelector('.wm-item-picker');
    }

    function hiddenItemId(row) {
        return row.querySelector('input[type="hidden"][name$="-item_id"]');
    }

    function clearPicker(picker) {
        // Remove selected chip and show search box
        var selected = picker.querySelector('.wm-item-picker-selected');
        if (selected) selected.remove();
        var search = picker.querySelector('.wm-item-picker-search');
        if (search) search.hidden = false;
        var hidden = picker.querySelector('input[type="hidden"]');
        if (hidden) hidden.value = '';
    }

    function clearRow(row) {
        row.querySelectorAll('input').forEach(function (input) {
            input.value = '';
        });
        var picker = pickerWidget(row);
        if (picker) clearPicker(picker);
        var slot = row.querySelector('.wm-loot-slot');
        if (slot) {
            slot.replaceChildren();
            slot.hidden = true;
        }
    }

    function addRow(section) {
        var total = totalFormsInput(section);
        if (!total) return null;
        var newIndex = parseInt(total.value, 10);
        if (isNaN(newIndex)) newIndex = 0;
        var pk = charPk(section);
        var template = document.getElementById('item-picker-row-template');
        if (!template) return null;
        var clone = template.content.cloneNode(true);
        var row = clone.querySelector('.wm-item-row');
        // Replace placeholders
        var nameBase = 'items_' + pk + '-' + newIndex;
        var idBase = 'id_items_' + pk + '-' + newIndex;
        clone.querySelectorAll('[name], [id], [for]').forEach(function (el) {
            ['name', 'id', 'for'].forEach(function (attr) {
                var val = el.getAttribute(attr);
                if (val) {
                    val = val.replace('__NAME__', nameBase)
                             .replace('__ID__', idBase)
                             .replace('__NAME_QTY__', nameBase + '-quantity')
                             .replace('__ID_QTY__', idBase + '-quantity')
                             .replace('__NAME_VAL__', nameBase + '-value_override')
                             .replace('__ID_VAL__', idBase + '-value_override');
                    el.setAttribute(attr, val);
                }
            });
        });
        // Update the search input id (it has a special pattern)
        var searchInput = clone.querySelector('input[type="search"]');
        if (searchInput) {
            searchInput.id = idBase + '_search';
        }
        // Update the picker widget's data attributes (they are already set from template)
        rowsContainer(section).appendChild(clone);
        total.value = newIndex + 1;
        // Initialize the picker widget for the new row by dispatching htmx:afterSwap
        var picker = row.querySelector('.wm-item-picker');
        if (picker) {
            picker.dispatchEvent(new Event('htmx:afterSwap', { bubbles: true }));
        }
        return row;
    }

    function readRows(section) {
        var result = [];
        itemRows(section).forEach(function (row) {
            var itemId = hiddenItemId(row);
            var data = {
                item: '', // not used for picker
                itemId: itemId ? itemId.value : '',
                quantity: (field(row, 'quantity') || {}).value || '',
                valueOverride: (field(row, 'value_override') || {}).value || '',
            };
            if (data.itemId) result.push(data);
        });
        return result;
    }

    function writeRow(row, data) {
        var hidden = hiddenItemId(row);
        var qty = field(row, 'quantity');
        var override = field(row, 'value_override');
        if (hidden) hidden.value = data.itemId;
        if (qty) qty.value = data.quantity;
        if (override) override.value = data.valueOverride;
        // Update picker widget: move selected chip from source? We'll handle in copyLoot.
        // Trigger change to refresh loot preview
        if (hidden) hidden.dispatchEvent(new Event('change', { bubbles: true }));
    }

    function copyPickerState(sourceRow, targetRow) {
        var sourcePicker = pickerWidget(sourceRow);
        var targetPicker = pickerWidget(targetRow);
        if (!sourcePicker || !targetPicker) return;
        var sourceChip = sourcePicker.querySelector('.wm-item-picker-chip');
        if (sourceChip) {
            // Clear target picker first
            clearPicker(targetPicker);
            // Clone the chip and append to target's selected area
            var targetSelected = targetPicker.querySelector('.wm-item-picker-selected');
            if (!targetSelected) {
                targetSelected = document.createElement('div');
                targetSelected.className = 'wm-item-picker-selected';
                targetPicker.insertBefore(targetSelected, targetPicker.querySelector('.wm-item-picker-search'));
            }
            var clone = sourceChip.cloneNode(true);
            targetSelected.appendChild(clone);
            // Update hidden input value
            var targetHidden = hiddenItemId(targetRow);
            var sourceHidden = hiddenItemId(sourceRow);
            if (targetHidden && sourceHidden) {
                targetHidden.value = sourceHidden.value;
            }
            // Hide search box
            var search = targetPicker.querySelector('.wm-item-picker-search');
            if (search) search.hidden = true;
        } else {
            clearPicker(targetPicker);
        }
    }

    function isTicked(section) {
        var box = document.getElementById('award-' + charPk(section));
        return !!(box && box.checked);
    }

    function copyLoot(source) {
        var sourceCoins = coinsInputs(source);
        var rows = readRows(source);
        document.querySelectorAll('.wm-char-section').forEach(function (target) {
            if (target === source || !isTicked(target)) return;
            var targetCoins = coinsInputs(target);
            // Copy each coin field by matching the suffix (_pp, _gp, _sp, _cp)
            sourceCoins.forEach(function (srcInput) {
                var match = srcInput.name.match(/-coins_(pp|gp|sp|cp)$/);
                if (!match) return;
                var suffix = match[1];
                targetCoins.forEach(function (tgtInput) {
                    if (tgtInput.name.endsWith('-coins_' + suffix)) {
                        tgtInput.value = srcInput.value;
                    }
                });
            });
            var sourceRows = itemRows(source);
            while (itemRows(target).length < rows.length) {
                if (!addRow(target)) break;
            }
            var targetRows = itemRows(target);
            for (var i = 0; i < targetRows.length; i++) {
                if (i < rows.length) {
                    writeRow(targetRows[i], rows[i]);
                    // Copy picker state (selected chip)
                    if (i < sourceRows.length) {
                        copyPickerState(sourceRows[i], targetRows[i]);
                    }
                } else {
                    clearRow(targetRows[i]);
                }
            }
        });
    }

    function init() {
        document.querySelectorAll('[data-wm-add-item], [data-wm-copy-loot]').forEach(function (btn) {
            btn.hidden = false;
        });
        document.addEventListener('click', function (e) {
            var addBtn = e.target.closest('[data-wm-add-item]');
            var copyBtn = e.target.closest('[data-wm-copy-loot]');
            var section = (addBtn || copyBtn) && (addBtn || copyBtn).closest('.wm-char-section');
            if (!section) return;
            if (addBtn) {
                var row = addRow(section);
                var input = row && row.querySelector('input[type="search"]');
                if (input) input.focus();
            } else {
                copyLoot(section);
            }
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();