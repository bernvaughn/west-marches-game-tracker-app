/* Shop shelf controls (U264-U266).
   Page-level script: it is included in the detail shell, not in the shelf
   fragment, so one binding survives the stock fragment swap (window guard).

   Keyboard:
   - Enter and clicks work natively on the shelf links and view-switch links.
   - Space activates a shelf item control or a view-switch link: the page
     does not scroll and a held key activates only once (no repeats).
   - The link that opened shared modal content is remembered; when the modal
     is dismissed, focus returns to it while it is still visible and in the
     DOM. Otherwise focus lands where the browser puts it.
 */
(function () {
  if (window.wmShopShelfControlsBound) return;
  window.wmShopShelfControlsBound = true;

  var selectors = ".wm-shelf-item, .wm-shelf-info, .wm-shelf-view-switch";
  var modalEl = document.getElementById("app-modal");
  var opener = null;

  function activate(link) {
    if (!link) return;
    // Synthetic clicks run the same htmx / navigation path as a real click;
    // modal.js cancels navigation for modal links.
    link.click();
  }

  document.body.addEventListener(
    "keydown",
    function (evt) {
      if (evt.key !== " " || evt.repeat) return;
      if (evt.target.matches("input, button, select, textarea, [contenteditable]"))
        return;
      var link = evt.target.closest(selectors);
      if (!link) return;
      evt.preventDefault();
      activate(link);
    },
    true
  );

  // Remember the last shelf control that had focus: it is the opener of any
  // modal content opened from the shelf.
  document.body.addEventListener("focusin", function (evt) {
    if (evt.target.closest(selectors)) opener = evt.target.closest(selectors);
  });

  if (modalEl) {
    modalEl.addEventListener("hidden.bs.modal", function () {
      if (!opener || !opener.isConnected) {
        opener = null;
        return;
      }
      var rect = opener.getBoundingClientRect();
      if (opener.hidden || (rect.width === 0 && rect.height === 0)) {
        opener = null;
        return;
      }
      opener.focus({ preventScroll: true });
      opener = null;
    });
  }
})();
