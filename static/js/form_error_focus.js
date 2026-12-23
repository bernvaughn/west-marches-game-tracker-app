/* form_error_focus: after a failed Save, focus the error summary and scroll
   the first error into view. With no summary, focus the first field that has
   aria-invalid="true" (never taking focus from a field in use). Works on the full page and inside the modal.
   Runs on DOMContentLoaded and on htmx:afterSwap / htmx:afterSettle so it
   catches both initial page loads and HTMX-swapped modal content.
   An element with data-focus-on-load gets focus and scroll on load when there is
   no error: an error always wins.
   CSP blocks inline JS and hx-on, so this is a separate deferred script. */
(function () {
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
      return true;
    }
    return false;
  }

  function focusOnLoadTarget() {
    var el = document.querySelector("[data-focus-on-load]");
    if (!el) return false;
    el.focus({ preventScroll: true });
    el.scrollIntoView({ block: "start" });
    return true;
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
