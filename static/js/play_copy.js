/* Play copy: post each tap at once and update the page in place. */
(function () {
  'use strict';

  var queue = Promise.resolve();

  function live() { return document.querySelector('[data-pc-live]'); }

  function say(text) {
    var el = live();
    if (!el) { return; }
    el.textContent = '';
    window.setTimeout(function () { el.textContent = text; }, 30);
  }

  function apply(data) {
    if (!data || !data.state) { return; }
    var state = data.state;
    var hp = document.querySelector('[data-pc-hp]');
    if (hp) { hp.textContent = state.hp + (data.max_hp === null || data.max_hp === undefined ? '' : ' of ' + data.max_hp); }
    var note = document.querySelector('[data-pc-death-note]');
    if (note && typeof data.death_note === 'string') {
      note.textContent = data.death_note;
      note.hidden = !data.death_note;
    }
    var temp = document.querySelector('[data-pc-temp]');
    if (temp && document.activeElement !== temp) { temp.value = state.temp_hp; }
    document.querySelectorAll('form[data-pc-death]').forEach(function (form) {
      var which = form.getAttribute('data-pc-death');
      var marked = state.death[which];
      form.querySelectorAll('.wm-pc-circle').forEach(function (button, index) {
        var n = index + 1;
        var on = n <= marked;
        button.setAttribute('aria-pressed', on ? 'true' : 'false');
        button.value = on ? 'death_clear' : 'death_mark';
        button.setAttribute('aria-label', 'Death save ' + which + ' ' + n + ' of 3, ' + (on ? 'marked' : 'not marked'));
      });
    });
    document.querySelectorAll('form[data-pc-box]').forEach(function (form) {
      var key = form.getAttribute('data-pc-box');
      var count = parseInt(form.getAttribute('data-pc-count'), 10);
      var name = form.getAttribute('data-pc-name');
      var spent = (state.spent && state.spent[key]) || 0;
      form.querySelectorAll('.wm-pc-circle').forEach(function (button, index) {
        var n = index + 1;
        var on = n <= spent;
        button.setAttribute('aria-pressed', on ? 'true' : 'false');
        button.value = on ? 'restore' : 'spend';
        button.setAttribute('aria-label', name + ' ' + n + ' of ' + count + ', ' + (on ? 'spent' : 'ready'));
      });
      var left = form.querySelector('[data-pc-left]');
      if (left) { left.textContent = (count - spent) + ' of ' + count + ' left'; }
      var wait = (state.wait && state.wait[key]) || 0;
      var waitEl = form.querySelector('[data-pc-wait]');
      if (waitEl) {
        waitEl.textContent = wait ? 'Back after ' + wait + ' more long rest' + (wait === 1 ? '' : 's') : '';
        waitEl.hidden = !wait;
      }
      var rollRow = form.querySelector('[data-pc-roll]');
      if (rollRow) { rollRow.hidden = !!wait; }
      var trade = form.querySelector('[data-pc-trade]');
      if (trade) {
        var select = trade.querySelector('select');
        var any = false;
        trade.querySelectorAll('option').forEach(function (option) {
          var paid = (state.spent && state.spent[option.value]) || 0;
          var amount = parseInt(option.getAttribute('data-pc-cost-amount') || '1', 10);
          var ok = parseInt(option.getAttribute('data-pc-cost-count'), 10) - paid >= amount;
          option.disabled = !ok;
          option.hidden = !ok;
          if (ok) { any = true; }
        });
        if (select && (!select.selectedOptions.length || select.selectedOptions[0].disabled)) {
          var first = Array.prototype.find.call(select.options, function (o) { return !o.disabled; });
          if (first) { select.value = first.value; }
        }
        trade.hidden = !(spent > 0 && any);
      }
    });
    if (data.announce) { say(data.announce); }
  }

  function afterRest(form, data) {
    var modal = form.closest('.modal');
    if (modal && window.bootstrap) {
      var top = window.scrollY;
      modal.addEventListener('hidden.bs.modal', function () {
        if (Math.abs(window.scrollY - top) > 1) { window.scrollTo(window.scrollX, top); }
      }, { once: true });
      bootstrap.Modal.getOrCreateInstance(modal).hide();
    }
    var left = data.left || {};
    document.querySelectorAll('input[data-pc-dice]').forEach(function (input) {
      var key = input.getAttribute('data-pc-dice');
      input.value = 0;
      if (key in left) { input.max = left[key]; }
    });
    document.querySelectorAll('[data-pc-dice-left]').forEach(function (el) {
      var key = el.getAttribute('data-pc-dice-left');
      if (key in left) { el.textContent = left[key]; }
    });
    var hp = form.querySelector('input[name="hp"]');
    if (hp) { hp.value = 0; }
  }

  function send(form, submitter) {
    var body = new FormData(form);
    if (submitter && submitter.name) { body.append(submitter.name, submitter.value); }
    var token = form.querySelector('input[name="csrfmiddlewaretoken"]');
    return fetch(form.action, {
      method: 'POST',
      body: body,
      credentials: 'same-origin',
      headers: {
        'X-CSRFToken': token ? token.value : '',
        'Accept': 'application/json'
      }
    }).then(function (response) {
      return response.json().catch(function () { return {}; }).then(function (data) {
        if (!response.ok) { say(data.error || 'That change did not save.'); return; }
        apply(data);
        document.querySelectorAll('.wm-messages .wm-alert').forEach(function (el) { el.remove(); });
        if (form.hasAttribute('data-pc-rest')) { afterRest(form, data); }
        var rollInput = form.querySelector('input[name="roll"]');
        if (rollInput) { rollInput.value = ''; }
        if (form.hasAttribute('data-pc-hp-form')) {
          var amount = form.querySelector('input[name="amount"]');
          if (amount) { amount.value = ''; }
        }
      });
    }).catch(function () {
      say('That change did not save. Check your connection.');
    });
  }

  document.addEventListener('submit', function (event) {
    var form = event.target;
    if (!form.matches || !form.matches('form[data-pc-act]')) { return; }
    event.preventDefault();
    var submitter = event.submitter || null;
    if (!submitter && form.contains(document.activeElement) && document.activeElement.type === 'submit') {
      submitter = document.activeElement;
    }
    queue = queue.then(function () { return send(form, submitter); });
  });

  document.addEventListener('wm:play-copy-state', function (event) { apply(event.detail); });

  // Phone fold for the reference block; the choice is kept per play copy.
  (function () {
    var box = document.querySelector('[data-pc-ref]');
    var toggle = box && box.querySelector('[data-pc-ref-toggle]');
    if (!toggle) { return; }
    var key = 'wm-pc-ref:' + box.getAttribute('data-pc-copy');
    function show(open) {
      if (open) { box.setAttribute('data-pc-ref-open', ''); } else { box.removeAttribute('data-pc-ref-open'); }
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    }
    var saved = null;
    try { saved = window.localStorage.getItem(key); } catch (e) { saved = null; }
    show(saved === 'open');
    toggle.addEventListener('click', function () {
      var open = !box.hasAttribute('data-pc-ref-open');
      show(open);
      try { window.localStorage.setItem(key, open ? 'open' : 'closed'); } catch (e) { /* storage off */ }
    });
  })();
})();
