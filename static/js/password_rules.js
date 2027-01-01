(function () {
  "use strict";
  // Marks the password rules as a person types, and adds a Show password button.
  // The server stays the judge. Only rules a browser can check are marked here.
  var SPECIAL = "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~";

  function hasKind(value, test) {
    for (var i = 0; i < value.length; i++) {
      if (test(value.charAt(i))) return true;
    }
    return false;
  }

  var CHECKS = {
    password_too_short: function (v, item) {
      return v.length >= parseInt(item.getAttribute("data-min-length") || "8", 10);
    },
    password_no_upper: function (v) {
      return hasKind(v, function (c) { return c !== c.toLowerCase(); });
    },
    password_no_lower: function (v) {
      return hasKind(v, function (c) { return c !== c.toUpperCase(); });
    },
    password_no_number: function (v) {
      return hasKind(v, function (c) { return c >= "0" && c <= "9"; });
    },
    password_no_symbol: function (v) {
      return hasKind(v, function (c) { return SPECIAL.indexOf(c) !== -1; });
    },
    password_entirely_numeric: function (v) {
      return !/^[0-9]+$/.test(v);
    },
  };

  function mark(item, met) {
    var text = item.getAttribute("data-rule-text");
    item.textContent = "";
    item.className = met ? "wm-rule-met" : "text-danger wm-rule-unmet";
    var glyph = document.createElement("span");
    glyph.className = "wm-rule-glyph";
    glyph.setAttribute("aria-hidden", "true");
    glyph.textContent = met ? "✓" : "✗";
    item.appendChild(glyph);
    item.appendChild(document.createTextNode(" " + text + " "));
    var word = document.createElement(met ? "span" : "strong");
    if (met) word.className = "text-body-secondary";
    word.textContent = met ? "Met" : "Not met";
    item.appendChild(word);
  }

  function setup(input) {
    var ids = (input.getAttribute("aria-describedby") || "").split(/\s+/);
    var list = null;
    ids.forEach(function (id) {
      var holder = id && document.getElementById(id);
      var found = holder && holder.querySelector(".wm-password-rules");
      if (found) list = found;
    });
    if (!list) return;
    var items = Array.prototype.slice.call(list.querySelectorAll("li[data-rule]"));
    items.forEach(function (item) {
      var clone = item.cloneNode(true);
      Array.prototype.forEach.call(clone.querySelectorAll(".wm-icon, strong, .text-body-secondary"), function (n) {
        n.parentNode.removeChild(n);
      });
      item.setAttribute("data-rule-text", clone.textContent.trim());
      item.setAttribute("data-rule-html", item.innerHTML);
      item.setAttribute("data-rule-class", item.className);
    });
    input.addEventListener("input", function () {
      var value = input.value;
      items.forEach(function (item) {
        if (value === "") {
          item.innerHTML = item.getAttribute("data-rule-html");
          item.className = item.getAttribute("data-rule-class");
          return;
        }
        var check = CHECKS[item.getAttribute("data-rule")];
        if (check) mark(item, check(value, item));
      });
    });
  }

  function addToggle(form) {
    var inputs = Array.prototype.slice.call(
      form.querySelectorAll('input[autocomplete="new-password"]')
    );
    if (!inputs.length) return;
    var button = document.createElement("button");
    button.type = "button";
    button.className = "btn btn-outline-secondary btn-sm wm-show-password";
    button.setAttribute("aria-pressed", "false");
    button.textContent = "Show password";
    button.addEventListener("click", function () {
      var show = button.getAttribute("aria-pressed") !== "true";
      inputs.forEach(function (input) {
        input.type = show ? "text" : "password";
      });
      button.setAttribute("aria-pressed", show ? "true" : "false");
      button.textContent = show ? "Hide password" : "Show password";
    });
    var wrap = document.createElement("div");
    wrap.className = "wm-field";
    wrap.appendChild(button);
    var last = inputs[inputs.length - 1].closest(".wm-field") || inputs[inputs.length - 1].parentNode;
    // Place the button after the last new-password field.
    last.parentNode.insertBefore(wrap, last.nextSibling);
  }

  function init() {
    var forms = [];
    Array.prototype.forEach.call(
      document.querySelectorAll('input[autocomplete="new-password"]'),
      function (input) {
        setup(input);
        if (input.form && forms.indexOf(input.form) === -1) forms.push(input.form);
      }
    );
    forms.forEach(addToggle);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
