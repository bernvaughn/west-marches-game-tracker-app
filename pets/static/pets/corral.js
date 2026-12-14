/**
 * Corral sell dialog focus management.
 *
 * - Capture the Sell link that opens the modal.
 * - Keep Tab/Shift+Tab inside the sell dialog.
 * - Return focus to the Sell link when the dialog closes.
 */
document.addEventListener('DOMContentLoaded', function () {
  const modal = document.getElementById('app-modal');
  if (!modal) return;

  let opener = null;
  let trapHandler = null;

  function focusableElements(dialog) {
    return Array.from(dialog.querySelectorAll(
      'a[href], button:not([disabled]), textarea, input, select, [tabindex]:not([tabindex="-1"])'
    ));
  }

  function trapFocus(dialog) {
    const els = focusableElements(dialog);
    if (!els.length) return;
    const first = els[0];
    const last = els[els.length - 1];

    trapHandler = function (e) {
      if (e.key !== 'Tab') return;
      e.preventDefault();
      const atFirst = document.activeElement === first;
      const atLast = document.activeElement === last;
      if (e.shiftKey) {
        (atFirst ? last : first).focus();
      } else {
        (atLast ? first : last).focus();
      }
    };
    dialog.addEventListener('keydown', trapHandler);
  }

  function releaseFocus() {
    if (!trapHandler) return;
    const content = modal.querySelector('.modal-content[data-app-modal]');
    if (content) content.removeEventListener('keydown', trapHandler);
    trapHandler = null;
  }

  modal.addEventListener('shown.bs.modal', function (e) {
    const trigger = e.relatedTarget;
    if (trigger && trigger.dataset.appModal) opener = trigger;
    const content = modal.querySelector('.modal-content[data-app-modal]');
    if (content) trapFocus(content);
  });

  modal.addEventListener('hidden.bs.modal', function () {
    releaseFocus();
    if (opener && document.contains(opener)) {
      opener.focus();
      opener = null;
    }
  });
});
