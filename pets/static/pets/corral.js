/**
 * Corral sell dialog focus management.
 *
 * - Keep Tab inside the sell dialog.
 * - Return focus to the Sell link when the dialog is closed.
 * - Capture the opener element and restore focus on modal hidden.
 * - Use event delegation to handle dynamically loaded modal content.
 */
document.addEventListener('DOMContentLoaded', function () {
  const modal = document.getElementById('app-modal');
  if (!modal) return;

  // Store the currently focused element before opening a dialog
  let lastFocusedElement = null;

  // Function to trap focus within a dialog
  function trapFocus(dialog) {
    lastFocusedElement = document.activeElement;
    const focusableElements = dialog.querySelectorAll('a[href], button:not([disabled]), textarea, input, select, [tabindex]:not([tabindex="-1"])');
    const first = focusableElements[0];
    const last = focusableElements[focusableElements.length - 1];

    // Remove any existing keydown handler to avoid duplicates
    dialog.removeEventListener('keydown', dialog._trapFocusHandler);
    dialog._trapFocusHandler = function (e) {
      if (e.key !== 'Tab') return;

      if (e.shiftKey) { // Shift + Tab
        if (document.activeElement === first) {
          e.preventDefault();
          last.focus();
        }
      } else { // Tab
        if (document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    dialog.addEventListener('keydown', dialog._trapFocusHandler);
  }

  // Function to restore focus to the opener element
  function restoreFocus() {
    if (lastFocusedElement) {
      lastFocusedElement.focus();
    }
  }

  // Use event delegation on the modal to handle dynamically loaded content
  modal.addEventListener('shown.bs.modal', function (e) {
    const dialog = e.target;
    if (dialog.matches('.modal-content[data-app-modal]')) {
      trapFocus(dialog);
    }
  });

  modal.addEventListener('hidden.bs.modal', function (e) {
    const dialog = e.target;
    if (dialog.matches('.modal-content[data-app-modal]')) {
      restoreFocus();
    }
  });
});
