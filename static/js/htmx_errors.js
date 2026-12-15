/**
 * Opt-in handler to allow htmx to swap 400 responses on marked forms.
 *
 * htmx 2.0.4 treats 4xx as errors with swap:false by default.
 * Add data-swap-on-400 to a form (or any ancestor of the triggering element)
 * to opt that specific request into swapping the 400 response.
 */
document.addEventListener("htmx:beforeSwap", function (evt) {
  const xhr = evt.detail.xhr;
  if (!xhr || xhr.status !== 400) {
    return;
  }
  const elt = evt.detail.requestConfig.elt;
  if (!elt) {
    return;
  }
  // Check if the triggering element or its form has the opt-in attribute
  const target = elt.closest("[data-swap-on-400]");
  if (target) {
    evt.detail.shouldSwap = true;
    evt.detail.isError = false;
  }
});

/**
 * Show an error in the shared modal when a modal request fails.
 *
 * htmx drops non-2xx responses silently, so without this the modal stays as it was.
 */
function showModalError(evt) {
  const target = evt.detail && evt.detail.target;
  if (!target || !target.matches || !target.matches("#app-modal .modal-content")) {
    return;
  }
  const el = function (tag, className, text) {
    const node = document.createElement(tag);
    if (className) {
      node.className = className;
    }
    if (text) {
      node.textContent = text;
    }
    return node;
  };
  const header = el("div", "modal-header");
  const titleWrap = el("div");
  titleWrap.appendChild(el("h2", "modal-title", "Something went wrong"));
  const close = el("button", "btn-close");
  close.type = "button";
  close.setAttribute("data-bs-dismiss", "modal");
  close.setAttribute("aria-label", "Close");
  header.appendChild(titleWrap);
  header.appendChild(close);
  const body = el(
    "div",
    "modal-body",
    "The server could not do this. Reload the page and try again.",
  );
  const footer = el("div", "modal-footer");
  const closeBtn = el("button", "btn btn-outline-secondary", "Close");
  closeBtn.type = "button";
  closeBtn.setAttribute("data-bs-dismiss", "modal");
  footer.appendChild(closeBtn);
  target.replaceChildren(header, body, footer);
  const modalEl = document.getElementById("app-modal");
  if (modalEl && window.bootstrap) {
    window.bootstrap.Modal.getOrCreateInstance(modalEl).show();
  }
}
document.addEventListener("htmx:responseError", showModalError);
document.addEventListener("htmx:sendError", showModalError);
