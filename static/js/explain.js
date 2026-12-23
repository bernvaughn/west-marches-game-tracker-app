// "What's this?" control (U987). One delegated listener set on document.
// Enter and Space on the native button arrive as click.
(function () {
  var open = null; // the open button
  function bubbleOf(btn) {
    return document.getElementById(btn.getAttribute('aria-controls'));
  }
  function close() {
    if (!open) return;
    var b = bubbleOf(open);
    if (b) { b.hidden = true; b.style.left = ''; }
    open.setAttribute('aria-expanded', 'false');
    open = null;
  }
  function clamp(b) {
    b.style.left = '';
    var r = b.getBoundingClientRect();
    var w = document.documentElement.clientWidth;
    var shift = 0;
    if (r.right > w - 8) shift = w - 8 - r.right;
    if (r.left + shift < 8) shift = 8 - r.left;
    if (shift) b.style.left = shift + 'px';
  }
  function show(btn) {
    var b = bubbleOf(btn);
    if (!b) return;
    b.hidden = false;
    btn.setAttribute('aria-expanded', 'true');
    open = btn;
    clamp(b);
  }
  document.addEventListener('click', function (e) {
    var btn = e.target.closest ? e.target.closest('[data-wm-explain]') : null;
    if (btn) {
      var was = open === btn;
      close();
      if (!was) show(btn);
      return;
    }
    if (open && !(e.target.closest && e.target.closest('.wm-explain-bubble'))) close();
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && open) {
      var btn = open;
      close();
      btn.focus();
    }
  });
  document.addEventListener('htmx:beforeSwap', function (e) {
    if (open && e.target && e.target.contains && e.target.contains(open)) open = null;
  });
})();
