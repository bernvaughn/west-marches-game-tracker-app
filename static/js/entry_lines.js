(function () {
    if (window.__entryLinesBound) return;
    window.__entryLinesBound = true;

    function addLine() {
        var container = document.getElementById('line-forms');
        var template = document.getElementById('line-row-template');
        if (!container || !template) return;
        var form = container.closest('form');
        var total = form.querySelector('input[name$="-TOTAL_FORMS"]');
        var index = parseInt(total.value, 10) || 0;
        var html = template.innerHTML.split('__prefix__').join(String(index));
        var holder = document.createElement('div');
        holder.innerHTML = html;
        var row = holder.querySelector('[data-line-row]');
        if (!row) return;
        container.appendChild(row);
        total.value = index + 1;
        if (typeof htmx !== 'undefined') htmx.process(row);
        row.dispatchEvent(new CustomEvent('htmx:afterSwap', {
            bubbles: true,
            detail: { target: row }
        }));
    }

    document.addEventListener('click', function (event) {
        var add = event.target.closest('#add-line');
        if (add) {
            addLine();
            return;
        }
        var btn = event.target.closest('.remove-line');
        if (!btn) return;
        var row = btn.closest('[data-line-row]');
        if (!row) return;
        var del = row.querySelector('input[name$="-DELETE"]');
        if (del) del.checked = true;
        row.hidden = true;
    });
})();
