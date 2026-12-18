/* Review inbox keys: j/k move, a approve, r reject, o open. */
(function () {
  "use strict";

  function init() {
    var list = document.getElementById("inbox-list");
    var pane = document.getElementById("inbox-preview");
    if (!list || !pane || list.dataset.inboxReady) return;
    list.dataset.inboxReady = "1";
    var index = -1;

    function rows() {
      return Array.prototype.slice.call(list.querySelectorAll("[data-inbox-row]"));
    }

    function hint(text) {
      var el = document.getElementById("inbox-hint");
      if (el) el.textContent = text;
    }

    function select(i, load) {
      var all = rows();
      all.forEach(function (r) {
        r.classList.remove("active");
        r.removeAttribute("aria-current");
      });
      if (!all.length) {
        index = -1;
        pane.innerHTML = "";
        pane.dataset.settledKey = "";
        return;
      }
      index = Math.max(0, Math.min(i, all.length - 1));
      var row = all[index];
      row.classList.add("active");
      row.setAttribute("aria-current", "true");
      row.scrollIntoView({ block: "nearest" });
      hint("");
      if (load !== false && window.htmx) {
        window.htmx.ajax("GET", row.dataset.previewUrl, { target: "#inbox-preview", swap: "innerHTML" });
      }
    }

    function current() {
      return index >= 0 ? rows()[index] : null;
    }

    function previewMatches(row) {
      var card = pane.querySelector("[data-preview-key]");
      // htmx binds the new forms when the swap settles, so wait for that too.
      return (
        !!card &&
        card.dataset.previewKey === row.dataset.itemKey &&
        pane.dataset.settledKey === row.dataset.itemKey
      );
    }

    function focusReasonWhenReady(row, tries) {
      tries = tries || 0;
      var reason = document.getElementById("inbox-reason");
      if (previewMatches(row) && reason) {
        reason.focus();
      } else if (tries < 40) {
        window.setTimeout(function () {
          focusReasonWhenReady(row, tries + 1);
        }, 50);
      }
    }

    function isTyping(t) {
      if (!t || !t.tagName) return false;
      var tag = t.tagName;
      return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || t.isContentEditable;
    }

    window.addEventListener(
      "keydown",
      function (e) {
        if (e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return;
        if (document.querySelector(".modal.show")) return;
        if (isTyping(e.target)) {
          if (e.target.id === "inbox-reason" && e.key === "Escape") {
            e.preventDefault();
            e.target.blur();
          }
          return;
        }
        var row = current();
        var key = e.key;
        if (key === "j" || key === "ArrowDown") {
          e.preventDefault();
          select(index + 1);
        } else if (key === "k" || key === "ArrowUp") {
          e.preventDefault();
          select(index < 0 ? 0 : index - 1);
        } else if (key === "a" || key === "r") {
          e.preventDefault();
          if (!row) return;
          var approve = key === "a";
          if (row.dataset[approve ? "quickApprove" : "quickReject"] !== "1") {
            hint("This one needs more than yes or no. Press o to open its page.");
            return;
          }
          if (!previewMatches(row)) {
            hint("The preview is still loading. Try again.");
            return;
          }
          if (approve) {
            var btn = document.querySelector("#inbox-approve button[type=submit]");
            if (btn) btn.click();
          } else {
            var reason = document.getElementById("inbox-reason");
            if (reason) reason.focus();
          }
        } else if (key === "o") {
          if (!row) return;
          e.preventDefault();
          window.location.href = row.dataset.openUrl;
        }
      },
      true
    );

    list.addEventListener("click", function (e) {
      var row = e.target.closest("[data-inbox-row]");
      if (!row) return;
      var target = e.target.closest("button, form, .btn");
      if (target) {
        var at = rows().indexOf(row);
        if (target.matches("[data-inbox-reject]")) {
          e.preventDefault();
          select(at);
          focusReasonWhenReady(row);
        } else if (target.matches("[data-inbox-approve]")) {
          index = at;
        }
        return;
      }
      e.preventDefault();
      select(rows().indexOf(row));
    });

    document.body.addEventListener("htmx:afterSettle", function (e) {
      if (e.detail && e.detail.target === pane) {
        var card = pane.querySelector("[data-preview-key]");
        pane.dataset.settledKey = card ? card.dataset.previewKey : "";
      }
    });

    document.body.addEventListener("htmx:afterSwap", function (e) {
      if (e.detail && e.detail.target && e.detail.target.id === "inbox-list") {
        if (pane.contains(document.activeElement)) document.activeElement.blur();
        select(index);
      }
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
