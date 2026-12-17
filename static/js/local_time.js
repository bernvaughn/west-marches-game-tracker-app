// Session times in the reader's own time zone (U559).
// A deferred script that appends "(7:00 PM your time)" in the reader's zone
// after each <time data-club-zone> whose clock reading differs from the club's.
// Shows the date too when the reader's date differs. Does nothing when JS is off.
(function () {
  "use strict";

  function fmtTime(instant, timeZone) {
    return new Intl.DateTimeFormat("en-US", {
      timeZone: timeZone,
      hour: "numeric",
      minute: "2-digit",
    }).format(instant);
  }

  function fmtDate(instant, timeZone) {
    return new Intl.DateTimeFormat("en-GB", {
      timeZone: timeZone,
      weekday: "short",
      day: "numeric",
      month: "short",
    }).format(instant);
  }

  function process(el) {
    var clubZone = el.dataset.clubZone;
    var instant = Date.parse(el.getAttribute("datetime"));
    if (!clubZone || isNaN(instant)) return;
    var reader = Intl.DateTimeFormat().resolvedOptions().timeZone;
    if (!reader || reader === clubZone) return;
    var clubTime = fmtTime(instant, clubZone);
    var readerTime = fmtTime(instant, reader);
    var clubDate = fmtDate(instant, clubZone);
    var readerDate = fmtDate(instant, reader);
    if (clubTime === readerTime && clubDate === readerDate) return;
    var text;
    if (clubDate === readerDate) {
      text = " (" + readerTime + " your time)";
    } else {
      text = " (" + readerDate + ", " + readerTime + " your time)";
    }
    var span = document.createElement("span");
    span.className = "local-time";
    span.textContent = text;
    el.insertAdjacentElement("afterend", span);
  }

  function init(root) {
    if (!root || !root.querySelectorAll) return;
    var els = Array.prototype.slice.call(
      root.querySelectorAll('time[data-club-zone][datetime]')
    );
    if (root.matches && root.matches('time[data-club-zone][datetime]')) {
      els.push(root);
    }
    els.forEach(function (el) {
      if (el.dataset.localTimeDone === "true") return;
      el.dataset.localTimeDone = "true";
      try {
        process(el);
      } catch (e) {
        // A bad zone in an old browser must not break the page.
      }
    });
  }

  if (document.readyState !== "loading") {
    init(document);
  } else {
    document.addEventListener("DOMContentLoaded", function () {
      init(document);
    });
  }
  document.addEventListener("htmx:afterSettle", function (evt) {
    init(evt.target || document);
  });
})();
