/**
 * Loot row tools for the bulk award form.
 * - "Add item" appends an item row to one character (no limit in the UI).
 * - "Copy this loot to all picked characters" copies coins and item rows
 *   from one character to every other ticked character.
 * Without JavaScript the buttons stay hidden and the form keeps its 3 rows.
 */
(function () {
    'use strict';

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
        var selected = picker.querySelector('.wm-item-picker-selected');
        if (selected) selected.remove();
        var search = picker.querySelector('.wm-item-picker-search');
        if (search) search.hidden = false;
        var hidden = picker.querySelector('input[type="hidden"]');
        if (hidden) hidden.value = '';
        delete picker.dataset.pickerReady;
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
        // Update the search input id
        var searchInput = clone.querySelector('input[type="search"]');
        if (searchInput) {
            searchInput.id = idBase + '_search';
        }
        rowsContainer(section).appendChild(clone);
        // Every row needs a loot-preview slot. The row template keeps none so
        // the page render still shows exactly one slot per item row.
        var lootSlot = document.createElement('div');
        lootSlot.className = 'col-12 wm-loot-slot';
        lootSlot.hidden = true;
        row.appendChild(lootSlot);
        total.value = newIndex + 1;
        // Process htmx attributes then initialise the picker widget
        if (typeof htmx !== 'undefined') {
            htmx.process(row);
        }
        row.dispatchEvent(new CustomEvent('htmx:afterSwap', {
            bubbles: true,
            detail: { target: row }
        }));
        return row;
    }

    function readRows(section) {
        var result = [];
        itemRows(section).forEach(function (row) {
            var itemId = hiddenItemId(row);
            var data = {
                item: '',
                itemId: itemId ? itemId.value : '',
                quantity: (field(row, 'quantity') || {}).value || '',
                valueOverride: (field(row, 'value_override') || {}).value || '',
            };
            if (data.itemId || data.quantity) result.push(data);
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
        if (hidden) hidden.dispatchEvent(new Event('change', { bubbles: true }));
    }

    function copyPickerState(sourceRow, targetRow) {
        var sourcePicker = pickerWidget(sourceRow);
        var targetPicker = pickerWidget(targetRow);
        if (!sourcePicker || !targetPicker) return;
        // Ensure target picker is initialised before copying state
        if (targetPicker.dataset.pickerReady !== 'true') {
            if (typeof htmx !== 'undefined') {
                htmx.process(targetRow);
            }
            targetRow.dispatchEvent(new CustomEvent('htmx:afterSwap', {
                bubbles: true,
                detail: { target: targetRow }
            }));
        }
        var sourceChip = sourcePicker.querySelector('.wm-item-picker-chip');
        if (sourceChip) {
            clearPicker(targetPicker);
            var targetSelected = targetPicker.querySelector('.wm-item-picker-selected');
            if (!targetSelected) {
                targetSelected = document.createElement('div');
                targetSelected.className = 'wm-item-picker-selected';
                targetSelected.setAttribute('aria-live', 'polite');
                targetPicker.insertBefore(targetSelected, targetPicker.querySelector('.wm-item-picker-search'));
            }
            var clone = sourceChip.cloneNode(true);
            targetSelected.appendChild(clone);
            var targetHidden = hiddenItemId(targetRow);
            var sourceHidden = hiddenItemId(sourceRow);
            if (targetHidden && sourceHidden) {
                targetHidden.value = sourceHidden.value;
            }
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