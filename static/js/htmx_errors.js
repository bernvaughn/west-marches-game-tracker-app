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