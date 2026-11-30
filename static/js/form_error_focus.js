/* form_error_focus: after a failed Save, focus the error summary and scroll
   the first error into view. Works on the full page and inside the modal.
   Runs on DOMContentLoaded and on htmx:afterSwap / htmx:afterSettle so it
   catches both initial page loads and HTMX-swapped modal content.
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

  function onReady() {
    focusFirstError();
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
    }
  });
})();
