(function () {
  "use strict";
  var SELECTOR = "form[data-submit-once]";
  var BUSY = "data-submit-once-busy";
  var MARK = "data-submit-once-disabled";

  function buttons(form) {
    var list = Array.prototype.slice.call(
      form.querySelectorAll('button[type="submit"], button:not([type]), input[type="submit"]')
    );
    if (form.id) {
      var outside = document.querySelectorAll(
        'button[form="' + form.id + '"], input[type="submit"][form="' + form.id + '"]'
      );
      Array.prototype.forEach.call(outside, function (b) {
        if (list.indexOf(b) === -1) list.push(b);
      });
    }
    return list;
  }

  function release(form) {
    form.removeAttribute(BUSY);
    buttons(form).forEach(function (b) {
      if (b.hasAttribute(MARK)) {
        b.removeAttribute(MARK);
        b.disabled = false;
      }
    });
  }

  document.addEventListener(
    "submit",
    function (evt) {
      var form = evt.target.closest ? evt.target.closest(SELECTOR) : null;
      if (!form) return;
      if (form.hasAttribute(BUSY)) {
        evt.preventDefault();
        evt.stopImmediatePropagation();
        return;
      }
      form.setAttribute(BUSY, "");
      setTimeout(function () {
        buttons(form).forEach(function (b) {
          if (!b.disabled) {
            b.setAttribute(MARK, "");
            b.disabled = true;
          }
        });
      }, 0);
    },
    true
  );

  window.addEventListener("pageshow", function () {
    Array.prototype.forEach.call(document.querySelectorAll(SELECTOR), release);
  });

  document.addEventListener("htmx:afterRequest", function (evt) {
    var elt = evt.detail && evt.detail.elt;
    var form = elt && elt.closest ? elt.closest(SELECTOR) : null;
    if (form) release(form);
  });
})();
