// Shared tooltips (U59). Add data-wm-tooltip and a title to any element; U60 can reuse it.
// Bootstrap shows the tooltip on hover and keyboard focus. Re-run after htmx swaps.
// Coin units (U986) get a tooltip on first use: hover shows it, a tap pins it, a second tap hides it.
// Character preview tooltips (S3): fetch preview on shown.bs.tooltip for [data-wm-preview-url].
(function () {
  function touchOnly() {
    return !!(window.matchMedia && window.matchMedia('(hover: none)').matches);
  }
  function init(root) {
    if (!root || !root.querySelectorAll || !window.bootstrap) return;
    var els = Array.prototype.slice.call(root.querySelectorAll('[data-wm-tooltip]'));
    if (root.matches && root.matches('[data-wm-tooltip]')) els.push(root);
    els.forEach(function (el) {
      if (el.matches('[data-bs-toggle="dropdown"]')) return;
      if (el.matches('.wm-coin-unit')) return;
      // A labelled button already says what it does; a tap tooltip only gets in the way.
      if (touchOnly() && el.textContent.trim() !== '') return;
      window.bootstrap.Tooltip.getOrCreateInstance(el, { trigger: 'hover focus' });
    });
    // Character preview tooltips
    var previewEls = Array.prototype.slice.call(root.querySelectorAll('[data-wm-preview-url]'));
    previewEls.forEach(function (el) {
      var tooltip = window.bootstrap.Tooltip.getOrCreateInstance(el, {
        trigger: 'hover focus',
        html: true,
        title: 'Loading…',
      });
      // Fetch preview data when tooltip is shown
      el.addEventListener('shown.bs.tooltip', function onShow() {
        if (el.dataset.wmPreviewLoaded === 'true') return;
        var url = el.dataset.wmPreviewUrl;
        fetch(url, { headers: { 'X-Requested-With': 'XMLHttpRequest' } })
          .then(function (r) {
            if (!r.ok) throw new Error('Failed to load preview');
            return r.json();
          })
          .then(function (data) {
            var html = buildPreviewHtml(data);
            tooltip.setContent({ '.tooltip-inner': html });
            el.dataset.wmPreviewLoaded = 'true';
          })
          .catch(function () {
            tooltip.setContent({ '.tooltip-inner': '<div class="text-danger small">Failed to load preview</div>' });
          });
      });
      // Reset loaded flag when tooltip hides so it refreshes next time
      el.addEventListener('hide.bs.tooltip', function () {
        el.dataset.wmPreviewLoaded = 'false';
      });
    });
  }
  function buildPreviewHtml(data) {
    var coins = data.coins_available || '—';
    var junkCount = data.junk_count || 0;
    var junkValue = data.junk_value || 0;
    var downtime = data.downtime || 0;
    var todo = data.todo || 0;
    var level = data.level ? 'Level ' + data.level : '—';
    var charClass = data.class || '—';
    var species = data.species || '—';
    return `
      <div class="wm-preview-card p-2">
        <div class="d-flex align-items-center gap-2 mb-2">
          <span class="wm-avatar wm-avatar-sm" aria-hidden="true">${data.name ? escapeHtml(data.name[0].toUpperCase()) : '?'}</span>
          <div>
            <div class="fw-bold small">${escapeHtml(data.name)}</div>
            <div class="text-muted small">${escapeHtml(level)} · ${escapeHtml(charClass)} · ${escapeHtml(species)}</div>
          </div>
        </div>
        <div class="row g-1 text-center small">
          <div class="col-6"><div class="fw-bold">${escapeHtml(coins)}</div><div class="text-muted">Coins</div></div>
          <div class="col-6"><div class="fw-bold">${junkCount}</div><div class="text-muted">Junk</div></div>
          <div class="col-6"><div class="fw-bold">${downtime}</div><div class="text-muted">Downtime</div></div>
          <div class="col-6"><div class="fw-bold">${todo}</div><div class="text-muted">To do</div></div>
        </div>
      </div>
    `;
  }
  function escapeHtml(text) {
    var div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
  }
  function dispose(root) {
    if (!root || !root.querySelectorAll || !window.bootstrap) return;
    // Include root itself if it has tooltip attributes (like init does).
    var els = Array.prototype.slice.call(root.querySelectorAll('[data-wm-tooltip]'));
    if (root.matches && root.matches('[data-wm-tooltip]')) els.push(root);
    els.forEach(function (el) {
      var t = window.bootstrap.Tooltip.getInstance(el);
      if (t) t.dispose();
    });
    var previewEls = Array.prototype.slice.call(root.querySelectorAll('[data-wm-preview-url]'));
    if (root.matches && root.matches('[data-wm-preview-url]')) previewEls.push(root);
    previewEls.forEach(function (el) {
      var t = window.bootstrap.Tooltip.getInstance(el);
      if (t) t.dispose();
    });
  }

  // Patch Bootstrap's tooltip methods to be null-safe on _activeTrigger.
  // Bootstrap 5.3.3 dispose() sets _activeTrigger=null. Queued show()/hide()
  // callbacks then call _isWithActiveTrigger() which does Object.values(null)
  // -> TypeError: Cannot convert undefined or null to object. Or _leave() /
  // _enter() try to set this._activeTrigger.click = ... on null.
  // Returning true from _isWithActiveTrigger makes queued callbacks no-ops;
  // bail-out in _leave/_enter avoids property assignment on null.
  if (window.bootstrap && window.bootstrap.Tooltip) {
    var proto = window.bootstrap.Tooltip.prototype;

    var origIsWithActiveTrigger = proto._isWithActiveTrigger;
    if (typeof origIsWithActiveTrigger === 'function') {
      proto._isWithActiveTrigger = function () {
        if (!this._activeTrigger) return true;
        return origIsWithActiveTrigger.call(this);
      };
    }

    var origLeave = proto._leave;
    if (typeof origLeave === 'function') {
      proto._leave = function (t) {
        if (!this._activeTrigger) return;
        return origLeave.call(this, t);
      };
    }

    var origEnter = proto._enter;
    if (typeof origEnter === 'function') {
      proto._enter = function (t) {
        if (!this._activeTrigger) return;
        return origEnter.call(this, t);
      };
    }
  }

  // Coin unit tooltips (U986). One listener on document; the tooltip is made on first use.
  var pinned = null;
  function coinTip(el) {
    return window.bootstrap.Tooltip.getOrCreateInstance(el, { trigger: 'manual' });
  }
  function unitOf(e) {
    return e.target && e.target.closest ? e.target.closest('.wm-coin-unit') : null;
  }
  document.addEventListener('pointerover', function (e) {
    var unit = unitOf(e);
    if (!unit || e.pointerType !== 'mouse' || !window.bootstrap) return;
    coinTip(unit).show();
  });
  document.addEventListener('pointerout', function (e) {
    var unit = unitOf(e);
    if (!unit || e.pointerType !== 'mouse' || unit === pinned || !window.bootstrap) return;
    if (e.relatedTarget && unit.contains(e.relatedTarget)) return;
    coinTip(unit).hide();
  });
  document.addEventListener('click', function (e) {
    if (!window.bootstrap) return;
    var unit = unitOf(e);
    var old = pinned;
    if (old) coinTip(old).hide();
    if (unit && unit !== old) {
      coinTip(unit).show();
      pinned = unit;
    } else {
      pinned = null;
    }
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && pinned && window.bootstrap) {
      coinTip(pinned).hide();
      pinned = null;
    }
  });

  // Remove any tooltip whose trigger left the page (no mouseleave reaches a detached trigger).
  function removeOrphans() {
    document.querySelectorAll('.tooltip').forEach(function (tip) {
      var id = tip.id;
      var owned = false;
      if (id) {
        document.querySelectorAll('[aria-describedby]').forEach(function (el) {
          var ids = (el.getAttribute('aria-describedby') || '').split(/\s+/);
          if (el.isConnected && ids.indexOf(id) !== -1) owned = true;
        });
      }
      if (!owned) tip.remove();
    });
  }
  // Bootstrap shows a hover/focus tooltip in a timeout. A tap that closes a pop-up can reach
  // show() after the pop-up began to hide. Block that late show.
  document.addEventListener('show.bs.tooltip', function (e) {
    var trigger = e.target;
    if (!trigger || !trigger.isConnected) return e.preventDefault();
    var modal = trigger.closest && trigger.closest('.modal');
    if (modal && !modal.classList.contains('show')) e.preventDefault();
  });
  // Dispose tooltips inside a pop-up as it starts to close, before modal.js empties it.
  document.addEventListener('hide.bs.modal', function (e) {
    if (!e.defaultPrevented) dispose(e.target);
  });
  document.addEventListener('hidden.bs.modal', removeOrphans);
  document.addEventListener('htmx:afterSettle', removeOrphans);

  document.addEventListener('DOMContentLoaded', function () { init(document); });
  document.addEventListener('htmx:load', function (e) { init(e.detail.elt); });
  document.addEventListener('htmx:beforeSwap', function (e) {
    if (pinned && e.detail.target && e.detail.target.contains(pinned)) pinned = null;
    dispose(e.detail.target);
  });
  document.addEventListener('show.bs.dropdown', function (e) {
    var target = e.target && e.target.closest('[data-wm-tooltip]');
    var t = window.bootstrap && window.bootstrap.Tooltip.getInstance(target);
    if (t) t.hide();
  });
  // Expose dispose for other modules (e.g., modal.js) to safely dispose tooltips.
  window.wmTooltips = { dispose: dispose };
})();

// Character selector dropdown item click handler
(function () {
  function init(root) {
    if (!root || !root.querySelectorAll) return;
    root.querySelectorAll('.wm-character-dropdown .dropdown-item[data-character-pk]').forEach(function (item) {
      item.addEventListener('click', function (e) {
        e.preventDefault();
        var pk = this.dataset.characterPk;
        var form = this.closest('form.character-selector');
        if (!form) return;
        var hidden = form.querySelector('#id_character_selector');
        if (hidden) hidden.value = pk;
        if (form.requestSubmit) {
          form.requestSubmit();
        } else {
          form.submit();
        }
      });
    });
  }
  document.addEventListener('DOMContentLoaded', function () { init(document); });
  document.addEventListener('htmx:load', function (e) { init(e.detail.elt); });
})();