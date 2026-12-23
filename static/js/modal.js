/* Shared modal (U33). A link with data-app-modal and hx-get loads into
   #app-modal .modal-content. The server closes it with HX-Trigger: appModalClose. */
/* htmx cancels the click on an HTML <a>, but not on an SVG <a> (hex map tiles).
   Cancel it here so the browser does not navigate. Do not use hx-on: the CSP blocks it. */
document.addEventListener("click", function (evt) {
  var link = evt.target instanceof Element && evt.target.closest("a[data-app-modal]");
  if (link && link.hasAttribute("hx-get")) evt.preventDefault();
});
document.addEventListener("DOMContentLoaded", function () {
  var modalEl = document.getElementById("app-modal");
  if (!modalEl) return;
  var content = modalEl.querySelector(".modal-content");
  var pendingEscape = false;
  var shownDone = false;

  /* Name the pop-up after its first .modal-title. No fallback: a pop-up without a
     title is a bug that scripts/test_modal_titles.py catches. */
  function nameModal() {
    var title = content.querySelector(".modal-title");
    if (!title) {
      modalEl.removeAttribute("aria-labelledby");
      return;
    }
    if (!title.id) title.id = "app-modal-title";
    modalEl.setAttribute("aria-labelledby", title.id);
  }

  document.body.addEventListener("htmx:afterSwap", function (evt) {
    if (evt.detail.target !== content && content.contains(evt.detail.target)) {
      nameModal();
    } else if (evt.detail.target === content) {
      nameModal();
      bootstrap.Modal.getOrCreateInstance(modalEl).show();
      if (!modalEl.contains(document.activeElement)) {
        modalEl.focus({ preventScroll: true });
      }
    }
  });
  document.body.addEventListener("appModalClose", function () {
    var instance = bootstrap.Modal.getInstance(modalEl);
    if (instance) instance.hide();
  });
  modalEl.addEventListener("show.bs.modal", function () {
    shownDone = false;
    pendingEscape = false;
  });
  modalEl.addEventListener("shown.bs.modal", function () {
    shownDone = true;
    if (pendingEscape) {
      pendingEscape = false;
      var instance = bootstrap.Modal.getInstance(modalEl);
      if (instance) instance.hide();
    }
  });
  modalEl.addEventListener("hidden.bs.modal", function () {
    content.innerHTML = "";
    modalEl.removeAttribute("aria-labelledby");
    pendingEscape = false;
    shownDone = false;
  });
  document.addEventListener("keydown", function (evt) {
    if (evt.key === "Escape" && modalEl.classList.contains("show") && !shownDone) {
      pendingEscape = true;
    }
  });
});

/* Prevent default navigation for modal links inside SVG (SVGAElement).
   htmx only calls preventDefault() on HTMLAnchorElement, so SVG <a> links
   with data-app-modal and hx-get would navigate instead of opening the modal. */
document.addEventListener("click", function (evt) {
  var link = evt.target.closest("a[data-app-modal][hx-get]");
  if (!link) return;
  if (evt.defaultPrevented) return;
  if (evt.button !== 0) return;
  if (evt.ctrlKey || evt.metaKey || evt.shiftKey || evt.altKey) return;
  evt.preventDefault();
}, true);
