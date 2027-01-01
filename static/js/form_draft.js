(function () {
  "use strict";

  const PREFIX = "wm-draft:";
  const MAX_AGE = 7 * 24 * 60 * 60 * 1000;
  const SKIP_TYPES = ["hidden", "password", "file", "submit", "button", "reset", "image"];
  const SKIP_NAMES = ["csrfmiddlewaretoken", "once_token"];
  const ERRORS = ".is-invalid, .invalid-feedback, .errorlist";
  const FORM = "form[data-wm-draft-key]";
  let quiet = false;

  function read(key) {
    try {
      const raw = localStorage.getItem(PREFIX + key);
      return raw ? JSON.parse(raw) : null;
    } catch (e) {
      return null;
    }
  }

  function write(key, entry) {
    try {
      localStorage.setItem(PREFIX + key, JSON.stringify(entry));
    } catch (e) {
      /* private mode or full quota: skip the draft */
    }
  }

  function remove(key) {
    try {
      localStorage.removeItem(PREFIX + key);
    } catch (e) {
      /* nothing to remove */
    }
  }

  function here() {
    return location.pathname + location.search;
  }

  function fields(form) {
    return Array.from(form.elements).filter(function (el) {
      return (
        el.name &&
        !el.disabled &&
        SKIP_TYPES.indexOf(el.type) === -1 &&
        SKIP_NAMES.indexOf(el.name) === -1 &&
        el.type !== "search" &&
        !el.closest(".wm-item-picker") &&
        !el.closest("[data-wm-nodraft]")
      );
    });
  }

  function groupChanged(form, el) {
    if (el.type === "checkbox" || el.type === "radio") {
      return Array.from(form.elements).some(function (other) {
        return other.name === el.name && other.type === el.type && other.checked !== other.defaultChecked;
      });
    }
    if (el.type === "select-multiple") {
      return Array.from(el.options).some(function (o) {
        return o.selected !== o.defaultSelected;
      });
    }
    if (el.type === "select-one") {
      const fallback = el.options.length ? el.options[0].value : "";
      const original = Array.from(el.options).find(function (o) {
        return o.defaultSelected;
      });
      return el.value !== (original ? original.value : fallback);
    }
    return el.value !== el.defaultValue;
  }

  function collect(form) {
    const out = {};
    const onlyChanged = form.hasAttribute("data-wm-draft-changed-only") && !form.querySelector(ERRORS);
    fields(form).forEach(function (el) {
      if (onlyChanged && !groupChanged(form, el)) return;
      if (el.type === "checkbox" || el.type === "radio") {
        if (!out[el.name]) out[el.name] = [];
        if (el.checked) out[el.name].push(el.value);
      } else if (el.type === "select-multiple") {
        out[el.name] = Array.from(el.selectedOptions).map(function (o) {
          return o.value;
        });
      } else {
        out[el.name] = el.value;
      }
    });
    return out;
  }

  function save(form, submitted) {
    const key = form.getAttribute("data-wm-draft-key");
    const fieldsNow = collect(form);
    if (form.hasAttribute("data-wm-draft-changed-only") && !submitted && !Object.keys(fieldsNow).length) {
      remove(key);
      return;
    }
    write(key, {
      v: 1,
      saved: Date.now(),
      url: here(),
      submitted: Boolean(submitted),
      fields: fieldsNow,
    });
  }

  function apply(form, stored) {
    let changed = false;
    fields(form).forEach(function (el) {
      if (!Object.prototype.hasOwnProperty.call(stored, el.name)) return;
      const value = stored[el.name];
      if (el.type === "checkbox" || el.type === "radio") {
        const on = Array.isArray(value) && value.indexOf(el.value) !== -1;
        if (el.checked !== on) {
          el.checked = on;
          changed = true;
        }
      } else if (el.type === "select-multiple") {
        const list = Array.isArray(value) ? value : [];
        Array.from(el.options).forEach(function (o) {
          const on = list.indexOf(o.value) !== -1;
          if (o.selected !== on) {
            o.selected = on;
            changed = true;
          }
        });
      } else if (typeof value === "string" && el.value !== value) {
        el.value = value;
        changed = true;
      }
    });
    return changed;
  }

  function fire(form) {
    quiet = true;
    try {
      form.dispatchEvent(new Event("input", { bubbles: true }));
      form.dispatchEvent(new Event("change", { bubbles: true }));
    } finally {
      quiet = false;
    }
  }

  function banner(form) {
    const box = document.createElement("div");
    box.className =
      "alert alert-info d-flex flex-wrap align-items-center justify-content-between gap-2";
    box.setAttribute("role", "status");
    box.setAttribute("data-wm-draft-banner", "");
    const text = document.createElement("span");
    text.textContent = "Draft restored";
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn btn-outline-secondary";
    button.setAttribute("data-wm-draft-discard", "");
    button.textContent = "Discard draft";
    box.appendChild(text);
    box.appendChild(button);
    form.parentNode.insertBefore(box, form);
  }

  function navigationType() {
    const nav = performance.getEntriesByType && performance.getEntriesByType("navigation")[0];
    return nav ? nav.type : "";
  }

  function sweep() {
    try {
      const names = [];
      for (let i = 0; i < localStorage.length; i++) names.push(localStorage.key(i));
      names.forEach(function (name) {
        if (!name || name.indexOf(PREFIX) !== 0) return;
        let entry = null;
        try {
          entry = JSON.parse(localStorage.getItem(name));
        } catch (e) {
          entry = null;
        }
        if (!entry || typeof entry.saved !== "number" || Date.now() - entry.saved > MAX_AGE) {
          localStorage.removeItem(name);
        }
      });
    } catch (e) {
      /* storage unavailable */
    }
  }

  function settle(key, form) {
    const entry = read(key);
    if (!entry || !entry.submitted) return;
    if (form && form.querySelector(ERRORS)) {
      entry.submitted = false;
      entry.keep = true;
      write(key, entry);
      return;
    }
    if (form && form.hasAttribute("data-wm-draft-drop-after-submit") && navigationType() === "navigate") {
      remove(key);
      return;
    }
    if (!form && entry.url === here()) {
      remove(key);
    } else if (
      navigationType() === "navigate" &&
      document.referrer &&
      document.referrer.slice(-entry.url.length) === entry.url
    ) {
      remove(key);
    } else {
      entry.submitted = false;
      write(key, entry);
    }
  }

  function settleAll(full) {
    if (!full) return;
    sweep();
    document.querySelectorAll("[data-wm-draft-clear]").forEach(function (el) {
      remove(el.getAttribute("data-wm-draft-clear"));
    });
    const seen = {};
    document.querySelectorAll(FORM).forEach(function (form) {
      seen[form.getAttribute("data-wm-draft-key")] = form;
    });
    try {
      for (let i = 0; i < localStorage.length; i++) {
        const name = localStorage.key(i);
        if (name && name.indexOf(PREFIX) === 0) {
          const key = name.slice(PREFIX.length);
          settle(key, seen[key] || null);
        }
      }
    } catch (e) {
      /* storage unavailable */
    }
  }

  function restore() {
    document.querySelectorAll(FORM).forEach(function (form) {
      if (form.hasAttribute("data-wm-draft-ready")) return;
      form.setAttribute("data-wm-draft-ready", "");
      const key = form.getAttribute("data-wm-draft-key");
      const entry = read(key);
      if (!entry || entry.keep || !entry.fields) {
        if (entry && entry.keep) {
          delete entry.keep;
          write(key, entry);
        }
        return;
      }
      if (apply(form, entry.fields)) {
        fire(form);
        banner(form);
      } else if (form.hasAttribute("data-wm-draft-changed-only")) {
        remove(key);
      }
    });
  }

  function init(full) {
    settleAll(full);
    restore();
  }

  function onEdit(event) {
    if (quiet) return;
    const target = event.target;
    if (!target || !target.closest) return;
    const form = target.form || target.closest("form");
    if (!form || !form.matches(FORM) || target === form) return;
    save(form, false);
  }

  document.addEventListener("input", onEdit);
  document.addEventListener("change", onEdit);

  document.addEventListener("submit", function (event) {
    const form = event.target;
    if (form && form.matches && form.matches(FORM)) save(form, true);
  });

  document.addEventListener("click", function (event) {
    const button = event.target.closest && event.target.closest("[data-wm-draft-discard]");
    if (!button) return;
    const banner = button.closest("[data-wm-draft-banner]");
    const form = banner && banner.nextElementSibling;
    if (!form || !form.matches(FORM)) return;
    remove(form.getAttribute("data-wm-draft-key"));
    form.reset();
    fire(form);
    banner.remove();
    const first = fields(form)[0];
    if (first) first.focus();
  });

  document.addEventListener("htmx:afterSettle", function () {
    init(false);
  });

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () {
      init(true);
    });
  } else {
    init(true);
  }
})();
