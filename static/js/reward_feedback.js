/* Reward feedback: one sound switch, the tones and a short vibration.
   Shared by the container reveal and the downtime wheel.
   Choice kept in localStorage key "rewardSound". */
(function () {
  if (window.wmRewardFeedback) return;
  var KEY = "rewardSound";
  var OLD_KEYS = ["containerFanfareSound", "downtimeSound"];
  var AUDIO_CTX = null;

  function read(key) {
    try { return localStorage.getItem(key); } catch (e) { return null; }
  }
  function soundOn() {
    var v = read(KEY);
    if (v === null) {
      var legacy = OLD_KEYS.some(function (k) { return read(k) === "on"; });
      if (!legacy) return false;
      try { localStorage.setItem(KEY, "on"); } catch (e) {}
      return true;
    }
    return v === "on";
  }
  function ensureAudio() {
    if (AUDIO_CTX) return AUDIO_CTX;
    var Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return null;
    try { AUDIO_CTX = new Ctx(); } catch (e) { return null; }
    return AUDIO_CTX;
  }
  function setSound(on) {
    try { localStorage.setItem(KEY, on ? "on" : "off"); } catch (e) {}
    if (on) {
      var ctx = ensureAudio(); // the click is the user gesture
      try { if (ctx && ctx.state === "suspended") ctx.resume(); } catch (e) {}
    }
    try {
      document.dispatchEvent(new CustomEvent("wm:reward-sound", { detail: { on: !!on } }));
    } catch (e) {}
  }
  var TONES = {
    pop: { from: 660, to: 1320, ramp: 0.08, gain: 0.12, dur: 0.15 },
    settle: { from: 880, to: 440, ramp: 0.12, gain: 0.1, dur: 0.18 },
    ding: { from: 880, to: null, ramp: 0, gain: 0.15, dur: 0.2 }
  };
  function play(kind) {
    var tone = TONES[kind];
    if (!tone || !soundOn()) return;
    var ctx = ensureAudio();
    if (!ctx) return;
    try {
      if (ctx.state === "suspended") ctx.resume();
      if (ctx.state !== "running") return;
      var t = ctx.currentTime;
      var osc = ctx.createOscillator();
      var gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(tone.from, t);
      if (tone.to) osc.frequency.exponentialRampToValueAtTime(tone.to, t + tone.ramp);
      gain.gain.setValueAtTime(tone.gain, t);
      gain.gain.exponentialRampToValueAtTime(0.001, t + tone.dur);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(t);
      osc.stop(t + tone.dur);
    } catch (e) { /* audio blocked or unavailable */ }
  }
  function vibrate() {
    try {
      var reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      var tapped = !navigator.userActivation || navigator.userActivation.hasBeenActive;
      if (typeof navigator.vibrate === "function" && !reduced && tapped) navigator.vibrate(30);
    } catch (e) {}
  }
  window.wmRewardFeedback = { soundOn: soundOn, setSound: setSound, play: play, vibrate: vibrate };
})();
