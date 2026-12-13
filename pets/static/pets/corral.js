/**
 * Corral sell dialog focus management.
 * 
 * - Keep Tab inside the sell dialog.
 * - Return focus to the Sell link when the dialog is closed.
 * - Capture the opener element and restore focus on modal hidden.
 * - Use event delegation to handle keypresses for focus trapping.
 */
document.addEventListener('DOMContentLoaded', function () {
  // Find all sell dialogs (modal content loaded via HTMX)
  const sellDialogs = document.querySelectorAll('#app-modal .modal-content[data-app-modal]');

  // Store the currently focused element before opening a dialog
  let lastFocusedElement = null;

  // Function to trap focus within a dialog
  function trapFocus(dialog) {
    lastFocusedElement = document.activeElement;
    const focusableElements = dialog.querySelectorAll('a[href], button:not([disabled]), textarea, input, select, [tabindex]:not([tabindex="-1"])');
    const first = focusableElements[0];
    const last = focusableElements[focusableElements.length - 1];

    dialog.addEventListener('keydown', function (e) {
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
    });
  }

  // Function to restore focus to the opener element
  function restoreFocus() {
    if (lastFocusedElement) {
      lastFocusedElement.focus();
    }
  }

  // Initialize focus trapping for each sell dialog
  sellDialogs.forEach(function (dialog) {
    // When the dialog is shown, trap focus
    dialog.addEventListener('shown.bs.modal', function () {
      trapFocus(dialog);
    });

    // When the dialog is hidden, restore focus
    dialog.addEventListener('hidden.bs.modal', function () {
      restoreFocus();
    });
  });
});