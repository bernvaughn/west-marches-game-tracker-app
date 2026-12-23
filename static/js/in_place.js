/* In-place updates: return focus by key and flash swapped rows.
   Page-level script (not in a fragment) so one binding sees every swap.

   - A control with data-wm-focus-key is remembered when used. If a swap removes
     it, focus moves to the element with the same key, else to the first heading
     of the swapped block.
   - After a swap, each element with data-wm-flash gets the class wm-flash.
 */
(function () {
  if (window.wmInPlaceBound) return;
  window.wmInPlaceBound = true;

  var lastEl = null;
  var lastKey = null;
  var waiting = false;

  function remember(evt) {
    var el = evt.target && evt.target.closest ? evt.target.closest("[data-wm-focus-key]") : null;
    if (!el) {
      if (evt.target && evt.target.closest && !evt.target.closest("#app-modal")) clear();
      return;
    }
    lastEl = el;
    lastKey = el.getAttribute("data-wm-focus-key");
  }
  document.addEventListener("click", remember, true);
  document.addEventListener("focusin", remember, true);

  function clear() {
    lastEl = null;
    lastKey = null;
  }

  function restoreFocus(block) {
    var key = lastKey;
    var target = null;
    if (key !== null) {
      target = document.querySelector('[data-wm-focus-key="' + CSS.escape(key) + '"]');
    }
    if (!target && block) {
      target = block.querySelector("h1, h2, h3, h4, h5, h6");
      if (target && !target.hasAttribute("tabindex")) target.setAttribute("tabindex", "-1");
    }
    clear();
    if (target) target.focus({ preventScroll: true });
  }

  function flash(evt) {
    var root = evt.target;
    if (!root || root.nodeType !== 1) return;
    var els = [];
    if (root.matches("[data-wm-flash]")) els.push(root);
    root.querySelectorAll("[data-wm-flash]").forEach(function (el) {
      els.push(el);
    });
    els.forEach(function (el) {
      el.classList.remove("wm-flash");
      void el.offsetWidth;
      el.classList.add("wm-flash");
      var done = function () {
        el.classList.remove("wm-flash");
      };
      el.addEventListener("animationend", done, { once: true });
      window.setTimeout(done, 2000);
    });
  }

  document.body.addEventListener("htmx:afterSwap", function (evt) {
    flash(evt);
    if (lastEl === null || lastEl.isConnected) return;
    var block = evt.detail && evt.detail.target && evt.detail.target.isConnected
      ? evt.detail.target
      : evt.target;
    var modal = document.getElementById("app-modal");
    if (modal && modal.classList.contains("show")) {
      if (waiting) return;
      waiting = true;
      modal.addEventListener(
        "hidden.bs.modal",
        function () {
          waiting = false;
          if (lastEl !== null && !lastEl.isConnected) restoreFocus(block.isConnected ? block : null);
        },
        { once: true }
      );
      return;
    }
    restoreFocus(block);
  });
})();
