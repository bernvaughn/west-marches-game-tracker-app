(function () {
  "use strict";
  var ONCE = "form[data-submit-once]";
  var BUSY = "data-submit-once-busy";
  var MARK = "data-submit-once-disabled";
  var OPT_OUT = "data-no-busy";
  var RELEASE_MS = 4000;
  var SUBMIT_BUTTONS = 'button[type="submit"], button:not([type]), input[type="submit"]';
  var timers = new WeakMap();
  var pressedOf = new WeakMap();
  var ownerOf = new WeakMap();

  function buttons(owner) {
    if (owner.tagName !== "FORM") return [owner];
    var list = Array.prototype.slice.call(owner.querySelectorAll(SUBMIT_BUTTONS));
    if (owner.id) {
      var outside = document.querySelectorAll(
        'button[form="' + owner.id + '"], input[type="submit"][form="' + owner.id + '"]'
      );
      Array.prototype.forEach.call(outside, function (b) {
        if (list.indexOf(b) === -1) list.push(b);
      });
    }
    return list;
  }

  function optedOut(form, submitter) {
    return form.hasAttribute(OPT_OUT) || (submitter && submitter.hasAttribute(OPT_OUT));
  }

  function isPost(form, submitter) {
    var method = (submitter && submitter.getAttribute("formmethod")) || form.getAttribute("method");
    return String(method || "get").toLowerCase() === "post";
  }

  function guarded(form, submitter) {
    if (optedOut(form, submitter)) return false;
    return form.matches(ONCE) || isPost(form, submitter);
  }

  function release(owner) {
    clearTimeout(timers.get(owner));
    timers.delete(owner);
    pressedOf.delete(owner);
    owner.removeAttribute(BUSY);
    buttons(owner).forEach(function (b) {
      b.classList.remove("wm-busy");
      b.removeAttribute("aria-busy");
      if (b.hasAttribute(MARK)) {
        b.removeAttribute(MARK);
        b.disabled = false;
      }
    });
  }

  function mark(owner, pressed, timed) {
    owner.setAttribute(BUSY, "");
    if (pressed) pressedOf.set(owner, pressed);
    clearTimeout(timers.get(owner));
    if (timed) {
      timers.set(
        owner,
        setTimeout(function () {
          release(owner);
        }, RELEASE_MS)
      );
    }
    // Next tick, so the pressed button's name and value still post.
    setTimeout(function () {
      if (!owner.hasAttribute(BUSY)) return;
      var hit = pressedOf.get(owner);
      buttons(owner).forEach(function (b) {
        if (b === hit) {
          b.classList.add("wm-busy");
          b.setAttribute("aria-busy", "true");
        }
        if (!b.disabled) {
          b.setAttribute(MARK, "");
          b.disabled = true;
        }
      });
    }, 0);
  }

  document.addEventListener(
    "submit",
    function (evt) {
      var form = evt.target;
      if (!form.closest) return;
      if (form.hasAttribute(BUSY)) {
        evt.preventDefault();
        evt.stopImmediatePropagation();
        return;
      }
      if (form.matches(ONCE) && !optedOut(form, evt.submitter)) {
        mark(form, evt.submitter, true);
      }
    },
    true
  );

  // Runs after every page and htmx listener: a submit that was stopped
  // (validation, fetch, htmx) does not start a busy state here.
  window.addEventListener("submit", function (evt) {
    var form = evt.target;
    if (evt.defaultPrevented || !form.closest || form.hasAttribute(BUSY)) return;
    if (guarded(form, evt.submitter)) mark(form, evt.submitter, true);
  });

  document.addEventListener("htmx:beforeRequest", function (evt) {
    var d = evt.detail || {};
    var elt = d.elt;
    var trigger = d.requestConfig && d.requestConfig.triggeringEvent;
    if (!elt || !elt.matches) return;
    var owner = null;
    var pressed = null;
    if (elt.tagName === "FORM") {
      if (!trigger || trigger.type !== "submit") return;
      pressed = trigger.submitter || null;
      if (optedOut(elt, pressed)) return;
      owner = elt;
    } else if (elt.matches(SUBMIT_BUTTONS)) {
      if (elt.hasAttribute(OPT_OUT) || (elt.form && elt.form.hasAttribute(OPT_OUT))) return;
      pressed = elt;
      owner = elt;
    } else {
      return;
    }
    ownerOf.set(elt, owner);
    mark(owner, pressed, false);
  });

  document.addEventListener("htmx:afterRequest", function (evt) {
    var elt = evt.detail && evt.detail.elt;
    if (!elt) return;
    var owner = ownerOf.get(elt) || (elt.closest ? elt.closest(ONCE) : null);
    if (owner) release(owner);
  });

  window.addEventListener("pageshow", function () {
    var all = document.querySelectorAll("[" + BUSY + "]");
    Array.prototype.forEach.call(all, release);
  });
})();
