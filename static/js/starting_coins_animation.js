/* Starting coin animation.
   Counts the starting coins up from zero on a new character sheet.
   Honours prefers-reduced-motion (instant final amount, no animation).
   Re-armed on htmx:afterSwap so a re-rendered sheet re-animates.
   Loaded with defer; CSP script-src 'self' compatible (no inline script).

   The count-up is also callable from other pages (for example the starting
   gear reveal):
     window.wmAnimateCoins(container, displayEl, targetCp, onDone)
       -> returns cancel() when it animates; cancel stops frames and onDone.
     window.wmFormatCoins(cp)       -> plain text, for announcements
     window.wmRenderCoins(el, cp)   -> fills el with the unit mark-up
   Only containers with #starting-coins-animation auto-start.
 */
(function () {
  function group(n) {
    return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  }

  // Mirrors ledger.coins.coin_items: [[amount, unit], ...] and a sign.
  function parts(cp) {
    var absCp = Math.abs(cp);
    var CP_PER_SP = 10;
    var CP_PER_GP = 100;
    var CP_PER_PP = 1000;
    var pp = 0, gp = 0, sp = 0, copper = 0, rest;
    if (absCp >= 10000 * CP_PER_GP) {
      pp = Math.floor(absCp / CP_PER_PP);
      rest = absCp % CP_PER_PP;
      gp = Math.floor(rest / CP_PER_GP);
      rest = rest % CP_PER_GP;
      sp = Math.floor(rest / CP_PER_SP);
      copper = rest % CP_PER_SP;
    } else {
      gp = Math.floor(absCp / CP_PER_GP);
      rest = absCp % CP_PER_GP;
      sp = Math.floor(rest / CP_PER_SP);
      copper = rest % CP_PER_SP;
    }
    var out = [];
    if (pp) out.push([pp, 'pp']);
    if (gp) out.push([gp, 'gp']);
    if (sp) out.push([sp, 'sp']);
    if (copper) out.push([copper, 'cp']);
    return out.length ? out : [[0, 'cp']];
  }

  function formatCoins(cp) {
    var sign = cp < 0 ? '-' : '';
    return sign + parts(cp).map(function (p) {
      return group(p[0]) + ' ' + p[1];
    }).join(' ');
  }

  // Fill el with the same mark-up as the "coins" template filter.
  function renderCoins(el, cp) {
    var units = window.wmCoinUnits;
    if (!units || !document.createElement) {
      el.textContent = formatCoins(cp);
      return;
    }
    var nodes = [];
    if (cp < 0) nodes.push(document.createTextNode('-'));
    parts(cp).forEach(function (p, i) {
      if (i) nodes.push(document.createTextNode(' '));
      var span = document.createElement('span');
      span.className = 'coin coin-' + p[1];
      span.appendChild(document.createTextNode(group(p[0]) + ' '));
      span.appendChild(units.unitElement(p[1]));
      nodes.push(span);
    });
    el.textContent = '';
    nodes.forEach(function (n) { el.appendChild(n); });
  }

  window.wmFormatCoins = formatCoins;
  window.wmRenderCoins = renderCoins;

  function animateCoins(container, displayEl, targetCp, onDone) {
    if (isNaN(targetCp)) {
      if (onDone) onDone();
      return;
    }
    var prefersReduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (prefersReduced) {
      renderCoins(displayEl, targetCp);
      if (onDone) onDone();
      return;
    }

    var DURATION = 2000;
    var startTime = null;
    var cancelled = false;
    var lastText = null;
    function step(timestamp) {
      if (cancelled) return;
      if (!startTime) startTime = timestamp;
      var progress = Math.min((timestamp - startTime) / DURATION, 1);
      var currentCp = Math.floor(progress * targetCp);
      var text = formatCoins(currentCp);
      if (text !== lastText) {
        lastText = text;
        renderCoins(displayEl, currentCp);
      }
      if (progress < 1) {
        requestAnimationFrame(step);
      } else {
        renderCoins(displayEl, targetCp);
        if (onDone) onDone();
      }
    }
    requestAnimationFrame(step);
    return function cancel() { cancelled = true; };
  }

  window.wmAnimateCoins = animateCoins;

  function init(root) {
    root.querySelectorAll('#starting-coins-animation').forEach(function (container) {
      if (container.dataset.started) return;
      container.dataset.started = '1';
      var targetCp = parseInt(container.dataset.coins, 10);
      var display = container.querySelector('#starting-coins-display');
      if (!display) return;
      animateCoins(container, display, targetCp);
    });
  }

  document.addEventListener('DOMContentLoaded', function () { init(document); });
  document.addEventListener('htmx:afterSwap', function (evt) { init(evt.detail.target || document); });
})();
