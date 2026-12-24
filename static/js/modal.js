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
  var opening = false;
  var closing = false;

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
  /* Do not let a late response reopen a pop-up the user closed. A trigger outside
     the pop-up still opens it. */
  document.body.addEventListener("htmx:beforeSwap", function (evt) {
    var target = evt.detail.target;
    if (!closing || !target || !content.contains(target)) return;
    var elt = evt.detail.elt || (evt.detail.requestConfig && evt.detail.requestConfig.elt);
    if (elt && (!elt.isConnected || modalEl.contains(elt))) evt.detail.shouldSwap = false;
  });
  modalEl.addEventListener("show.bs.modal", function () {
    shownDone = false;
    pendingEscape = false;
    opening = true;
    closing = false;
  });
  modalEl.addEventListener("hide.bs.modal", function () {
    closing = true;
    opening = false;
  });
  /* Bootstrap moves focus only at shown.bs.modal. Move it as soon as the pop-up shows. */
  var wasShown = false;
  new MutationObserver(function () {
    var isShown = modalEl.classList.contains("show");
    if (isShown && !wasShown && !modalEl.contains(document.activeElement)) {
      modalEl.focus({ preventScroll: true });
    }
    wasShown = isShown;
  }).observe(modalEl, { attributes: true, attributeFilter: ["class"] });
  modalEl.addEventListener("shown.bs.modal", function () {
    shownDone = true;
    opening = false;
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
    opening = false;
  });
  document.addEventListener("keydown", function (evt) {
    if (evt.key !== "Escape") return;
    if (opening) {
      pendingEscape = true;
    } else if (shownDone && modalEl.classList.contains("show")) {
      // A disabled submit button drops focus to body, so Bootstrap never sees Escape.
      var a = document.activeElement;
      if (!a || a === document.body) {
        var instance = bootstrap.Modal.getInstance(modalEl);
        if (instance) instance.hide();
      }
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

/* Focus return (A7). Remember the control outside the pop-up that opened it.
   When the pop-up hides and focus fell to body, put focus back there. */
(function () {
  var trigger = null;
  var triggerAction = null;
  function lost(modalEl) {
    var a = document.activeElement;
    return !a || a === document.body || modalEl.contains(a);
  }
  function focusable(el) {
    if (!el) return null;
    if (el.tagName === "FORM") el = el.querySelector("button[type=submit]:not([disabled])");
    return el && el.isConnected && !el.disabled ? el : null;
  }
  document.addEventListener("htmx:beforeRequest", function (evt) {
    var modalEl = document.getElementById("app-modal");
    var target = evt.detail && evt.detail.target;
    var elt = evt.detail && evt.detail.elt;
    if (!modalEl || !target || !elt) return;
    if (!target.matches || !target.matches("#app-modal .modal-content")) return;
    if (modalEl.contains(elt)) return;
    trigger = elt;
    triggerAction = elt.getAttribute("action");
  });
  document.addEventListener("DOMContentLoaded", function () {
    var modalEl = document.getElementById("app-modal");
    if (!modalEl) return;
    modalEl.addEventListener("hidden.bs.modal", function () {
      var t = trigger;
      var action = triggerAction;
      trigger = null;
      triggerAction = null;
      if (!t) return;
      setTimeout(function () {
        if (!lost(modalEl)) return;
        // A refresh can replace the trigger: find the same form again by its action.
        if (!t.isConnected && action) {
          t = Array.from(document.querySelectorAll("form")).find(function (f) {
            return f.getAttribute("action") === action;
          }) || t;
        }
        var el = focusable(t);
        if (!el && t.isConnected) {
          var card = t.closest("li, article");
          el = card && card.querySelector("h1, h2, h3, h4, h5, h6");
        }
        if (!el) el = document.querySelector("main");
        if (!el) return;
        if (!/^(A|BUTTON|INPUT|SELECT|TEXTAREA)$/.test(el.tagName) && !el.hasAttribute("tabindex")) {
          el.tabIndex = -1;
        }
        el.focus({ preventScroll: false });
      }, 0);
    });
  });
})();
