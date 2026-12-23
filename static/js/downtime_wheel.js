/* Downtime wheel (D3): spin to the slice the server already chose.
   In the shared modal the spin waits for shown.bs.modal: a CSS transition
   does not run while the modal is still display:none.
   Enhancements: replay, near-miss glow, particle burst, sound toggle. */
(function () {
  var DURATION = 4000;
  var PARTICLES = 30;
  var PARTICLE_MS = 800;
  var SPREAD = 70;
  var RARE_PARTICLES = 60;
  var RARE_PARTICLE_MS = 1400;
  var RARE_SPREAD = 110;
  var NEAR_MISS_MS = 500;
  var SOUND_KEY = "downtimeSound";
  var REDUCED = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var AUDIO_CTX = null;

  function revealResult(result) {
    if (!result) return;
    var isPhone = window.matchMedia && window.matchMedia("(max-width: 575.98px)").matches;
    if (!isPhone) return;
    result.scrollIntoView({ block: "nearest", behavior: REDUCED ? "auto" : "smooth" });
  }

  function fetchResult(result) {
    if (!result) return;
    result.hidden = false;
    result.focus({ preventScroll: true });
    revealResult(result);
    var url = result.dataset.resultUrl;
    if (!url) return;
    var modal = document.getElementById("app-modal");
    var inModal = !!(modal && modal.contains(result));
    var p = htmx.ajax("GET", url, { target: "[data-wheel-result]", swap: "outerHTML" });
    if (p && p.then) p.then(function () { refocusResult(inModal); });
  }

  function refocusResult(inModal) {
    var a = document.activeElement;
    if (a && a !== document.body && a.isConnected) return;
    var modal = document.getElementById("app-modal");
    var scope = inModal && modal ? modal : document;
    var fresh = scope.querySelector("[data-wheel-result]");
    if (fresh) fresh.focus({ preventScroll: true });
  }

  function soundOn() {
    try { return localStorage.getItem(SOUND_KEY) === "on"; } catch (e) { return false; }
  }
  function setSound(on) {
    try { localStorage.setItem(SOUND_KEY, on ? "on" : "off"); } catch (e) {}
  }
  function ensureAudio() {
    if (AUDIO_CTX) return AUDIO_CTX;
    var Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return null;
    try { AUDIO_CTX = new Ctx(); } catch (e) { return null; }
    return AUDIO_CTX;
  }
  function playDing() {
    if (!soundOn()) return;
    var ctx = ensureAudio();
    if (!ctx) return;
    try {
      if (ctx.state === "suspended") ctx.resume();
      if (ctx.state !== "running") return;
      var t = ctx.currentTime;
      var osc = ctx.createOscillator();
      var gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(880, t);
      gain.gain.setValueAtTime(0.15, t);
      gain.gain.exponentialRampToValueAtTime(0.001, t + 0.2);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(t);
      osc.stop(t + 0.2);
    } catch (e) { /* audio blocked or unavailable */ }
  }

  function land(fig, instant) {
    var disc = fig.querySelector(".wm-wheel-disc");
    if (instant) fig.classList.add("wm-wheel--instant");
    fig.classList.add("wm-wheel--landed");
    var path = disc && disc.querySelector("path[data-chosen-slice]");
    var label = disc && disc.querySelector("text[data-chosen-label]");
    if (path) disc.appendChild(path);
    if (label) disc.appendChild(label);
    var win = fig.querySelector("[data-wheel-win]");
    if (win && win.dataset.text) win.textContent = win.dataset.text;
    var skip = fig.querySelector("[data-wheel-skip]");
    if (skip) skip.hidden = true;
    var modal = fig.closest(".modal");
    if (modal) {
      modal.querySelectorAll("[data-wheel-next-job]").forEach(function (a) { a.hidden = false; });
    }
  }

  function spin(disc, data, result) {
    var s = data.slices[data.chosen];
    var jitter = data.has_roll ? 0 : (Math.random() * 0.7 - 0.35) * s.angle;
    var done = false;
    var fig = disc.closest("[data-downtime-wheel]");
    var skipBtn = fig && fig.querySelector("[data-wheel-skip]");
    function finish(skipped) {
      if (done) return;
      done = true;
      land(fig, skipped === true);
      if (skipped !== true) nearMiss(data);
      fetchResult(result);
      if (skipped !== true) {
        burst(data);
        playDing();
      }
    }
    if (skipBtn) {
      skipBtn.hidden = false;
      skipBtn.addEventListener("click", function () {
        if (done) return;
        disc.style.transition = "none";
        disc.style.transform = "rotate(" + data.final_rotation + "deg)";
        finish(true);
      });
    }
    disc.style.transition = "none";
    disc.style.transform = "rotate(0deg)";
    void disc.getBoundingClientRect();
    disc.style.transition = "transform " + DURATION / 1000 + "s cubic-bezier(.15,.85,.25,1)";
    disc.style.transform = "rotate(" + (360 * 5 + data.final_rotation + jitter) + "deg)";
    disc.addEventListener("transitionend", function () { finish(false); });
    setTimeout(function () { finish(false); }, DURATION + 1000);
  }

  function revealClose(fig) {
    var line = fig && fig.querySelector("[data-wheel-close]");
    if (line && line.dataset.text) line.textContent = line.dataset.text;
  }

  function nearMiss(data) {
    var fig = document.querySelector("[data-downtime-wheel]");
    revealClose(fig);
    if (REDUCED || !fig || !data.close) return;
    var p = fig.querySelector(".wm-wheel-disc path[data-near-miss]");
    if (!p) return;
    p.classList.add("wm-wheel-slice-near-miss");
    setTimeout(function () { p.classList.remove("wm-wheel-slice-near-miss"); }, NEAR_MISS_MS);
  }

  function burst(data) {
    if (REDUCED) return;
    var fig = document.querySelector("[data-downtime-wheel]");
    if (!fig) return;
    var canvas = fig.querySelector(".wm-wheel-particles");
    if (!canvas) return;
    var c = canvas.getContext("2d");
    if (!c) return;
    var dpr = window.devicePixelRatio || 1;
    var w = canvas.offsetWidth || 220;
    var h = canvas.offsetHeight || 220;
    canvas.width = w * dpr;
    canvas.height = h * dpr;
    c.scale(dpr, dpr);
    var cx = w / 2;
    var cy = h / 2;
    var particles = [];
    var rare = fig.hasAttribute("data-wm-rare-win");
    var count = rare ? RARE_PARTICLES : PARTICLES;
    var ms = rare ? RARE_PARTICLE_MS : PARTICLE_MS;
    var spread = rare ? RARE_SPREAD : SPREAD;
    for (var i = 0; i < count; i++) {
      var angle = Math.random() * Math.PI * 2;
      var speed = 0.4 + Math.random() * 2.6;
      particles.push({
        x: cx, y: cy,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed,
        size: 1 + Math.random() * 3,
        color: "hsl(45, 100%, 70%)"
      });
    }
    var start = performance.now();
    function frame(now) {
      var t = Math.min((now - start) / ms, 1);
      c.clearRect(0, 0, w, h);
      particles.forEach(function (p) {
        c.globalAlpha = 1 - t;
        c.fillStyle = p.color;
        c.beginPath();
        c.arc(p.x + p.vx * t * spread, p.y + p.vy * t * spread, p.size * (1 - t), 0, Math.PI * 2);
        c.fill();
      });
      if (t < 1) requestAnimationFrame(frame);
      else c.clearRect(0, 0, w, h);
    }
    requestAnimationFrame(frame);
  }

  function paint(btn) {
    btn.textContent = soundOn() ? "🔊" : "🔇";
    btn.setAttribute("aria-pressed", soundOn() ? "true" : "false");
  }

  function setupSound(root) {
    root.querySelectorAll("[data-sound-toggle]").forEach(function (btn) {
      if (btn.dataset.soundSetup) return;
      btn.dataset.soundSetup = "1";
      paint(btn);
      btn.addEventListener("click", function () {
        var on = soundOn();
        setSound(!on);
        paint(btn);
        if (!on) ensureAudio(); // user gesture: enable audio context
      });
    });
  }

  function init(root) {
    root.querySelectorAll("[data-downtime-wheel]").forEach(function (fig) {
      if (fig.dataset.started) return;
      fig.dataset.started = "1";
      var disc = fig.querySelector(".wm-wheel-disc");
      var script = fig.querySelector('script[type="application/json"]');
      var scope = fig.parentElement;
      var result = scope && scope.querySelector("[data-wheel-result]");
      if (!disc || !script || !result) return;
      var data = JSON.parse(script.textContent);
      var line = fig.querySelector("[data-wheel-close]");
      if (line) {
        line.dataset.text = line.textContent;
        line.textContent = "";
      }
      var win = fig.querySelector("[data-wheel-win]");
      if (win) {
        win.dataset.text = win.textContent;
        win.textContent = "";
      }
      if (REDUCED) {
        // With reduced motion, the wheel doesn't animate but the result still needs to be visible.
        // Reveal result after modal has layout.
        var modal = fig.closest(".modal");
        if (modal && !modal.classList.contains("show")) {
          modal.addEventListener("shown.bs.modal", function () { revealClose(fig); land(fig, true); fetchResult(result); }, { once: true });
        } else {
          revealClose(fig);
          land(fig, true);
          fetchResult(result);
        }
        return;
      }
      result.hidden = true;
      var modal = fig.closest(".modal");
      if (modal && !modal.classList.contains("show")) {
        modal.addEventListener("shown.bs.modal", function () { spin(disc, data, result); }, { once: true });
      } else {
        spin(disc, data, result);
      }
    });
    setupSound(root);
  }
  document.addEventListener("DOMContentLoaded", function () { init(document); });
  document.addEventListener("htmx:afterSwap", function (evt) { init(evt.detail.target || document); });
})();
