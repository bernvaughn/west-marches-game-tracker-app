/**
 * Club goal page: after "Give" swaps the card in place, grow each changed bar
 * from its old value to the new one, then show the met state. Focus the card.
 * The server has already decided every result; this only plays it.
 */
(function () {
  if (window.wmGoalBarBound) {
    return;
  }
  window.wmGoalBarBound = true;

  const DURATION = 700;

  function reducedMotion() {
    return window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  function fillBar(track) {
    const from = parseFloat(track.dataset.goalFrom);
    const to = parseFloat(track.dataset.goalTo);
    if (Number.isNaN(from) || Number.isNaN(to) || from === to || reducedMotion()) {
      return;
    }
    const row = track.closest("[data-goal-need]");
    const fill = document.createElement("span");
    fill.className = "wm-goal-fill";
    fill.setAttribute("aria-hidden", "true");
    track.appendChild(fill);
    if (row) {
      row.classList.add("is-filling");
    }
    const done = function () {
      fill.remove();
      if (row) {
        row.classList.remove("is-filling");
        if (row.querySelector(".wm-goal-need-met")) {
          row.classList.add("wm-flash");
        }
      }
    };
    const anim = fill.animate([{ width: from + "%" }, { width: to + "%" }], {
      duration: DURATION,
      easing: "ease-out",
      fill: "forwards",
    });
    anim.finished.then(done, done);
  }

  function moveFocus(evt) {
    const status = evt.detail.xhr ? evt.detail.xhr.status : 200;
    const card = document.getElementById("goal-give");
    if (!card) {
      return;
    }
    let target = null;
    if (status === 400) {
      target = card.querySelector('[aria-invalid="true"]');
    }
    target = target || document.getElementById("goal-give-title");
    if (target) {
      target.focus();
    }
  }

  document.body.addEventListener("htmx:afterSettle", function (evt) {
    const target = evt.detail && evt.detail.target;
    if (!target || target.id !== "goal-give") {
      return;
    }
    document.querySelectorAll("#goal-progress [data-goal-from]").forEach(fillBar);
    moveFocus(evt);
  });
})();
