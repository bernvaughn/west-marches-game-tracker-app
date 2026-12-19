(function () {
  "use strict";
  var form = document.querySelector("[data-play-notes]");
  if (!form || !window.fetch) return;
  var notes = form.querySelector("textarea[name=notes]");
  var status = form.querySelector("[data-notes-status]");
  var saveButton = form.querySelector("[data-notes-save]");
  var list = form.querySelector("[data-notes-conditions]");
  var full = form.querySelector("[data-notes-full]");
  var add = form.querySelector("[data-notes-add]");
  var newCondition = form.querySelector("input[name=new_condition]");
  var token = form.querySelector("input[name=csrfmiddlewaretoken]").value;
  var MAX = 10;
  var timer = null;
  var busy = false;
  var queued = false;
  var dirty = false;

  saveButton.hidden = true;

  function say(text) {
    status.textContent = text;
  }

  function render(conditions) {
    list.textContent = "";
    conditions.forEach(function (text, i) {
      var li = document.createElement("li");
      li.className = "d-flex align-items-center gap-2 mb-1";
      var span = document.createElement("span");
      span.className = "flex-grow-1 text-break";
      span.textContent = text;
      var hidden = document.createElement("input");
      hidden.type = "hidden";
      hidden.name = "conditions";
      hidden.value = text;
      var button = document.createElement("button");
      button.type = "submit";
      button.name = "remove";
      button.value = String(i);
      button.className = "btn btn-lg btn-outline-secondary";
      button.setAttribute("aria-label", "Remove condition " + text);
      button.textContent = "Remove";
      li.append(span, hidden, button);
      list.appendChild(li);
    });
    var isFull = conditions.length >= MAX;
    full.classList.toggle("d-none", !isFull);
    add.classList.toggle("d-none", isFull);
  }

  function errorText(data) {
    var parts = [];
    Object.keys((data && data.errors) || {}).forEach(function (key) {
      data.errors[key].forEach(function (e) {
        parts.push(e.message || e);
      });
    });
    return parts.join(" ") || "Try again.";
  }

  function send(submitter) {
    if (busy) {
      queued = submitter || true;
      return;
    }
    busy = true;
    var body = submitter ? new FormData(form, submitter) : new FormData(form);
    var sentNotes = notes.value;
    say("Saving…");
    fetch(form.action, {
      method: "POST",
      credentials: "same-origin",
      headers: { Accept: "application/json", "X-CSRFToken": token },
      body: body,
    })
      .then(function (response) {
        return response.json().then(
          function (data) { return { ok: response.ok, data: data }; },
          function () { return { ok: false, data: null }; }
        );
      })
      .then(function (result) {
        if (result.ok) {
          render(result.data.conditions);
          newCondition.value = "";
          if (notes.value === sentNotes) dirty = false;
          say("Saved");
        } else {
          say("Not saved: " + errorText(result.data));
        }
      })
      .catch(function () {
        say("Not saved: the network failed.");
      })
      .then(function () {
        busy = false;
        if (queued) {
          var next = queued === true ? undefined : queued;
          queued = false;
          send(next);
        }
      });
  }

  notes.addEventListener("input", function () {
    dirty = true;
    clearTimeout(timer);
    timer = setTimeout(function () { send(); }, 800);
  });
  notes.addEventListener("blur", function () {
    clearTimeout(timer);
    if (dirty) send();
  });
  form.addEventListener("submit", function (event) {
    event.preventDefault();
    clearTimeout(timer);
    send(event.submitter);
  });
  window.addEventListener("pagehide", function () {
    if (!dirty) return;
    fetch(form.action, {
      method: "POST",
      credentials: "same-origin",
      keepalive: true,
      headers: { Accept: "application/json", "X-CSRFToken": token },
      body: new FormData(form),
    });
  });
})();
