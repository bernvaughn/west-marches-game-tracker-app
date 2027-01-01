/* form_error_focus: after a failed Save, focus the error summary and scroll
   the first error into view. With no summary, focus the first field that has
   aria-invalid="true" (never taking focus from a field in use). Works on the full page and inside the modal.
   Runs on DOMContentLoaded and on htmx:afterSwap / htmx:afterSettle so it
   catches both initial page loads and HTMX-swapped modal content.
   An element with data-focus-on-load gets focus and scroll on load when there is
   no error: an error always wins.
   CSP blocks inline JS and hx-on, so this is a separate deferred script. */
(function () {
  let keepInViewTarget = null;

  function focusFirstError() {
    var summary = document.querySelector("[data-error-summary]");
    if (!summary) return;
    summary.focus({ preventScroll: false });
    var firstLink = summary.querySelector("a");
    if (firstLink) {
      firstLink.focus({ preventScroll: false });
    }
    summary.scrollIntoView({ block: "center" });
  }

  function focusFirstInvalid(root) {
    var fields = root.querySelectorAll('[aria-invalid="true"]');
    for (var i = 0; i < fields.length; i++) {
      var el = fields[i];
      if (el.disabled || el.type === "hidden" || !el.getClientRects().length) continue;
      el.focus({ preventScroll: true });
      el.scrollIntoView({ block: "center" });
      keepInViewTarget = el;
      keepInView(keepInViewTarget);
      return true;
    }
    return false;
  }

  function focusOnLoadTarget() {
    var el = document.querySelector("[data-focus-on-load]");
    if (!el) return false;
    el.focus({ preventScroll: true });
    el.scrollIntoView({ block: "start" });
    keepInViewTarget = el;
    keepInView(keepInViewTarget);
    return true;
  }

  function keepInView(el) {
    if (!el) return;
    let observer = new ResizeObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.target.contains(el)) {
          el.scrollIntoView({ block: "center", behavior: "instant" });
        }
      });
    });
    observer.observe(document.body);

    function cleanup() {
      observer.disconnect();
      window.removeEventListener('wheel', onInteraction, true);
      window.removeEventListener('touchstart', onInteraction, true);
      window.removeEventListener('pointerdown', onInteraction, true);
      window.removeEventListener('keydown', onInteraction, true);
    }

    function onInteraction() {
      cleanup();
      setTimeout(cleanup, 1500);
    }

    window.addEventListener('wheel', onInteraction, true);
    window.addEventListener('touchstart', onInteraction, true);
    window.addEventListener('pointerdown', onInteraction, true);
    window.addEventListener('keydown', onInteraction, true);
  }

  function onReady() {
    if (document.querySelector("[data-error-summary]")) {
      focusFirstError();
      return;
    }
    var active = document.activeElement;
    if (active && active !== document.body && active.matches("input, select, textarea")
        && active.getAttribute("aria-invalid") !== "true") return;
    if (focusFirstInvalid(document)) return;
    focusOnLoadTarget();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", onReady);
  } else {
    onReady();
  }

  document.body.addEventListener("htmx:afterSettle", function (evt) {
    var target = evt.detail.target;
    if (target.querySelector("[data-error-summary]")) {
      focusFirstError();
    } else if (target.closest && target.closest("[data-error-summary]")) {
      focusFirstError();
    } else if (target.querySelector && target.querySelector('[aria-invalid="true"]')) {
      var active = document.activeElement;
      if (!active || active === document.body || target.contains(active)) {
        focusFirstInvalid(target);
      }
    }
  });
})();
