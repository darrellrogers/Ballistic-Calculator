/* Darrell's Ballistic Calculator -- web front end.
 *
 * Presentation only. All the physics lives in ballistics.js, which is a
 * verified port of the Python engine (see tools/crosscheck.js). If a number
 * looks wrong, argue with the engine, not with this file.
 *
 * The whole thing is built for one situation: outdoors, one-handed, in the
 * sun, probably wearing ear protection. So the two zeros stay pinned to the
 * top while you change anything else, every number has a big +/- pair so
 * nothing needs typing at the bench, and it recalculates as you go rather
 * than hiding behind a button.
 */
(function () {
  "use strict";

  var B = window.Ballistics, P = window.Presets;

  var WIND_CLOCK = [
    "12 o'clock (head)", "1 o'clock", "2 o'clock", "3 o'clock (right)",
    "4 o'clock", "5 o'clock", "6 o'clock (tail)", "7 o'clock", "8 o'clock",
    "9 o'clock (left)", "10 o'clock", "11 o'clock"
  ];

  var MODES = {
    zero: {
      label: "Zero at", unit: "yd", step: 5, def: 200, max: 2000,
      hint: "You know what you sighted in at. This gives you the second " +
            "crossing and the whole curve."
    },
    near: {
      label: "Dead on at", unit: "yd", step: 5, def: 50, max: 2000,
      hint: "You only have a short bay. Enter the distance you are dead on " +
            "at now, and this finds the far zero it gives you."
    },
    pbr: {
      label: "Vitals", unit: "in", step: 1, def: 6, max: 60,
      hint: "Enter the vital zone height. This picks the sight-in distance " +
            "that lets you hold dead centre as far out as possible."
    }
  };

  var FIELDS = ["preset","drag","bc","mv","weight","mount","sight","target",
                "temp","ptype","pressure","altitude","humidity","wind",
                "windclock","look","maxrange","rstep"];
  var STEP_DECIMALS = { bc: 3, sight: 2, pressure: 2 };
  var STORE_KEY = "dbc.profile.v1";

  var $ = function (id) { return document.getElementById(id); };
  var mode = "zero";
  var targetByMode = {};
  var lastTrajectory = null;

  /* ------------------------------------------------------------- state */

  function loadState() {
    var raw;
    try { raw = JSON.parse(localStorage.getItem(STORE_KEY) || "{}"); }
    catch (e) { raw = {}; }
    if (raw.mode && MODES[raw.mode]) mode = raw.mode;
    targetByMode = raw.targetByMode || {};
    FIELDS.forEach(function (id) {
      if (id === "target") return;
      if (raw[id] !== undefined && $(id)) $(id).value = raw[id];
    });
  }

  function saveState() {
    var out = { mode: mode, targetByMode: targetByMode };
    FIELDS.forEach(function (id) { if ($(id)) out[id] = $(id).value; });
    try { localStorage.setItem(STORE_KEY, JSON.stringify(out)); } catch (e) {}
  }

  function num(id, fallback) {
    var v = parseFloat($(id).value);
    return isFinite(v) ? v : fallback;
  }

  /* -------------------------------------------------------------- setup */

  function populate() {
    var sel = $("preset");
    sel.appendChild(new Option("Custom", "Custom"));
    P.LOADS.forEach(function (l) { sel.appendChild(new Option(l.name, l.name)); });

    var m = $("mount");
    P.SIGHT_HEIGHTS.forEach(function (pair) {
      m.appendChild(new Option(pair[0], String(pair[1])));
    });

    var w = $("windclock");
    WIND_CLOCK.forEach(function (t, i) { w.appendChild(new Option(t, String(i))); });
  }

  function defaults() {
    $("preset").value = ".308 Win 168gr Federal GMM";
    applyPreset();
    $("mount").value = "1.5";
    $("temp").value = 59; $("ptype").value = "sea"; $("pressure").value = 29.92;
    $("altitude").value = 0; $("humidity").value = 50; $("wind").value = 0;
    $("windclock").value = "3"; $("look").value = 0;
    $("maxrange").value = 600; $("rstep").value = 50;
  }

  function applyPreset() {
    var name = $("preset").value;
    var d = P.LOADS.filter(function (l) { return l.name === name; })[0];
    if (!d) return;
    $("bc").value = d.bc;
    $("drag").value = d.dragModel;
    $("mv").value = d.muzzleVelocity;
    $("weight").value = d.weightGr;
    $("sight").value = (d.sightHeight || 1.5).toFixed(2);
    $("mount").value = String(d.sightHeight || 1.5);
  }

  function presetExtras() {
    var d = P.LOADS.filter(function (l) { return l.name === $("preset").value; })[0];
    if (!d) return {};
    return { caliberIn: d.caliberIn, bulletLengthIn: d.bulletLengthIn,
             twistIn: d.twistIn };
  }

  function setMode(next) {
    if (!MODES[next]) next = "zero";
    targetByMode[mode] = $("target").value;
    mode = next;
    ["zero","near","pbr"].forEach(function (k) {
      $("mode-" + k).setAttribute("aria-pressed", k === mode ? "true" : "false");
    });
    var m = MODES[mode];
    $("targetLabel").textContent = m.label;
    $("targetUnit").textContent = m.unit;
    $("modeHint").textContent = m.hint;
    $("target").step = m.step;
    $("target").max = m.max;
    $("target").value = targetByMode[mode] !== undefined ? targetByMode[mode] : m.def;
    recalc();
  }

  /* ------------------------------------------------------------- solving */

  function build() {
    var load = new B.Load(Object.assign({
      name: $("preset").value === "Custom" ? "Custom load" : $("preset").value,
      bc: num("bc", 0.5), dragModel: $("drag").value,
      muzzleVelocity: num("mv", 2700), weightGr: num("weight", 150),
      sightHeight: num("sight", 1.5)
    }, presetExtras()));

    var atm = new B.Atmosphere({
      tempF: num("temp", 59), pressureInHg: num("pressure", 29.92),
      humidity: Math.max(0, Math.min(100, num("humidity", 50))) / 100,
      altitudeFt: num("altitude", 0),
      isStation: $("ptype").value === "station"
    });

    var solver = new B.Solver(load, {
      atmosphere: atm,
      windSpeedMph: num("wind", 0),
      windAngleDeg: parseInt($("windclock").value, 10) * 30,
      lookAngleDeg: num("look", 0)
    });
    return solver;
  }

  function recalc() {
    var err = $("error");
    try {
      var solver = build();
      var maxRange = Math.max(25, num("maxrange", 600));
      var target = num("target", MODES[mode].def);
      var traj, extra = "", pbr = null;

      if (mode === "pbr") {
        var r = solver.pointBlankRange(target, maxRange);
        traj = r.trajectory; pbr = r.maxPbr;
        extra = "Sight in at " + yd(r.farZero) + " and hold dead centre from " +
                "the muzzle out to " + yd(pbr) + ".";
      } else {
        /* Always integrate past the zero itself, or a zero set beyond the card
         * length leaves the apex and far zero off the end of the solution. */
        maxRange = Math.max(maxRange, target * 1.15);
        if (mode === "near") {
          traj = solver.solveFromNearZero(target, maxRange);
          extra = "Sighted dead on at " + yd(target) + ", you are also dead " +
                  "on again at " + yd(traj.farZero()) + ".";
        } else {
          traj = solver.solve(target, maxRange);
        }
      }
      lastTrajectory = traj;
      err.classList.add("hide");
      render(traj, extra, pbr);
      saveState();
    } catch (e) {
      err.textContent = e && e.message ? e.message : String(e);
      err.classList.remove("hide");
      $("nearZero").textContent = "--";
      $("farZero").textContent = "--";
    }
  }

  /* ------------------------------------------------------------ rendering */

  function yd(v) { return v == null ? "--" : Math.round(v) + " yd"; }
  function sgn(v, dp) { return (v >= 0 ? "+" : "") + v.toFixed(dp === undefined ? 1 : dp); }

  function render(traj, extra, pbr) {
    var zeros = traj.zeros();
    var near = zeros.length ? zeros[0] : null;
    var far = zeros.length > 1 ? zeros[zeros.length - 1] : null;

    setZero("nearZero", near);
    setZero("farZero", far);

    var atm = traj.atmosphere, load = traj.load;
    $("zeroSub").textContent = load.name + "  ·  " + load.dragModel +
      " BC " + load.bc.toFixed(3) + "  ·  " +
      Math.round(load.muzzleVelocity) + " fps  ·  air " +
      Math.round(atm.densityRatio * 100) + "% of standard";

    renderStats(traj, pbr);
    renderNotes(traj, near, far, extra);
    renderChart(traj);
    renderCard(traj);
  }

  function setZero(id, v) {
    var el = $(id);
    if (v == null) { el.textContent = "none"; el.classList.add("none"); }
    else { el.textContent = String(Math.round(v)); el.classList.remove("none"); }
  }

  function stat(k, v, cls) {
    return '<div class="stat"><span class="k">' + k + '</span><span class="v' +
      (cls ? " " + cls : "") + '">' + v + "</span></div>";
  }

  function renderStats(traj, pbr) {
    var apex = traj.maxOrdinate();
    var html = "";
    if (pbr != null) {
      html += stat("Hold dead on out to", yd(pbr), "good");
      html += stat("Sight in at", yd(traj.zeroRangeYd));
    }
    html += stat("Highest above line of sight",
                 sgn(apex.dropIn) + " in at " + Math.round(apex.rangeYd) + " yd");
    html += stat("Bore angle above sight line",
                 traj.launchAngleMoa().toFixed(1) + " MOA");
    [100, 200, 300, 500].forEach(function (r) {
      if (r > traj.maxRangeYd()) return;
      var p = traj.at(r);
      html += stat("Drop at " + r + " yd",
                   sgn(p.dropIn) + " in &nbsp; " + sgn(p.dropMoa()) + " MOA");
    });
    var tr = traj.transonicRange();
    if (tr != null) html += stat("Goes transonic", yd(tr));
    if (traj.stability != null) {
      html += stat("Gyroscopic stability Sg", traj.stability.toFixed(2),
                   traj.stability >= 1.4 ? "good" : "bad");
    }
    $("stats").innerHTML = html;
  }

  function renderNotes(traj, near, far, extra) {
    var notes = [];
    var lobbed = traj.launchAngleMoa() > 20;
    if (extra && !lobbed) notes.push(extra);
    if (lobbed) {
      notes.push("The bore has to be lifted " +
        Math.round(traj.launchAngleMoa()) + " MOA to reach that zero, which " +
        "is lobbing rather than shooting. This cartridge does not have the " +
        "reach for it — pick a closer zero.");
    } else if (near != null && far == null) {
      notes.push("This zero only crosses the line of sight once: the bullet " +
        "is still climbing when it reaches your aiming point, so there is no " +
        "second crossing to confirm.");
    } else if (near != null) {
      notes.push("Confirm on paper at " + yd(near) + " if that is all the " +
        "room you have — a hit there means you are on at " + yd(far) + ".");
    }
    if (traj.stability != null && traj.stability < 1.4) {
      notes.push("Stability is marginal for this twist, so the real BC will " +
        "be lower than the number entered and the drop worse than shown.");
    }
    notes.push("Advertised muzzle velocity is a test-barrel figure. Verify on " +
      "paper before you trust this past 300 yards.");
    $("notes").innerHTML = notes.map(function (n) {
      return "<p style='margin:0 0 10px'>" + n + "</p>";
    }).join("");
  }

  /* The chart is the reason the two-zero idea clicks: you can see the path
   * cut the sight line on the way up and again on the way down. The vertical
   * scale is wildly exaggerated, which the caption says out loud. */
  function renderChart(traj) {
    var svg = $("chart");
    var W = 640, H = 300, L = 46, R = 14, T = 18, Bm = 30;
    var pts = traj.points, i;

    /* Window the chart on the crossing region rather than the whole card.
     * Past the far zero the drop runs away to tens of inches, and on that
     * scale the arc across the sight line -- the entire point of this picture
     * -- collapses into a couple of pixels. Show a little beyond the far zero
     * and stop. The range card is where you go for the long numbers. */
    var far = traj.farZero(), zs = traj.zeros();
    var maxR = traj.maxRangeYd();
    if (far != null) maxR = Math.min(maxR, far * 1.35);
    else if (zs.length) maxR = Math.min(maxR, Math.max(zs[0] * 2.5, 50));
    maxR = Math.max(maxR, 25);

    var lo = 0, hi = 0;
    for (i = 0; i < pts.length; i++) {
      if (pts[i].rangeYd > maxR) break;
      if (pts[i].dropIn < lo) lo = pts[i].dropIn;
      if (pts[i].dropIn > hi) hi = pts[i].dropIn;
    }
    var pad = Math.max((hi - lo) * 0.12, 0.5);
    lo -= pad; hi += pad;

    function X(r) { return L + (r / maxR) * (W - L - R); }
    function Y(d) { return T + (hi - d) / (hi - lo) * (H - T - Bm); }

    var parts = [];
    parts.push('<rect x="0" y="0" width="' + W + '" height="' + H +
               '" fill="none"/>');

    /* horizontal gridlines with drop labels */
    var ticks = niceTicks(lo, hi, 5);
    ticks.forEach(function (t) {
      var y = Y(t);
      parts.push('<line x1="' + L + '" y1="' + y + '" x2="' + (W - R) +
        '" y2="' + y + '" stroke="#2a2e37" stroke-width="1"/>');
      parts.push('<text x="' + (L - 6) + '" y="' + (y + 4) +
        '" fill="#98a0ad" font-size="11" text-anchor="end">' +
        (t > 0 ? "+" : "") + t.toFixed(Math.abs(hi - lo) < 12 ? 1 : 0) +
        '"</text>');
    });

    /* the line of sight itself */
    var y0 = Y(0);
    parts.push('<line x1="' + L + '" y1="' + y0 + '" x2="' + (W - R) +
      '" y2="' + y0 + '" stroke="#98a0ad" stroke-width="1.5" ' +
      'stroke-dasharray="6 4"/>');

    /* range ticks */
    var rt = niceTicks(0, maxR, 6);
    rt.forEach(function (r) {
      if (r < 0 || r > maxR) return;
      parts.push('<text x="' + X(r) + '" y="' + (H - 10) +
        '" fill="#98a0ad" font-size="11" text-anchor="middle">' +
        Math.round(r) + '</text>');
    });

    /* the bullet path */
    var d = "", last = pts[0];
    for (i = 0; i < pts.length; i += 2) {
      if (pts[i].rangeYd > maxR) break;
      last = pts[i];
      d += (d ? "L" : "M") + X(pts[i].rangeYd).toFixed(1) + " " +
           Y(pts[i].dropIn).toFixed(1) + " ";
    }
    d += "L" + X(last.rangeYd).toFixed(1) + " " + Y(last.dropIn).toFixed(1);
    parts.push('<path d="' + d + '" fill="none" stroke="#ffa41b" ' +
      'stroke-width="2.5" stroke-linejoin="round"/>');

    /* zero crossings */
    traj.zeros().forEach(function (z) {
      if (z > maxR) return;
      parts.push('<circle cx="' + X(z) + '" cy="' + y0 +
        '" r="5" fill="#4ecb71" stroke="#111318" stroke-width="2"/>');
      parts.push('<text x="' + X(z) + '" y="' + (y0 - 11) +
        '" fill="#4ecb71" font-size="12" font-weight="700" ' +
        'text-anchor="middle">' + Math.round(z) + '</text>');
    });

    /* apex */
    var apex = traj.maxOrdinate();
    if (apex.dropIn > 0.05 && apex.rangeYd <= maxR) {
      parts.push('<circle cx="' + X(apex.rangeYd) + '" cy="' + Y(apex.dropIn) +
        '" r="3" fill="#eef0f3"/>');
      parts.push('<text x="' + X(apex.rangeYd) + '" y="' +
        (Y(apex.dropIn) - 8) + '" fill="#eef0f3" font-size="11" ' +
        'text-anchor="middle">' + sgn(apex.dropIn) + '"</text>');
    }

    parts.push('<text x="' + ((L + W - R) / 2) + '" y="' + (H - 0) +
      '" fill="#98a0ad" font-size="10" text-anchor="middle">yards</text>');

    svg.innerHTML = parts.join("");
  }

  function niceTicks(lo, hi, count) {
    if (hi <= lo) return [lo];
    var raw = (hi - lo) / count;
    var mag = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10));
    var norm = raw / mag;
    var step = (norm < 1.5 ? 1 : norm < 3 ? 2 : norm < 7 ? 5 : 10) * mag;
    var out = [], t = Math.ceil(lo / step) * step;
    for (; t <= hi + 1e-9; t += step) out.push(Math.abs(t) < 1e-9 ? 0 : t);
    return out;
  }

  function renderCard(traj) {
    var step = Math.max(5, num("rstep", 50));
    var shown = Math.min(num("maxrange", 600), traj.maxRangeYd());
    var rows = traj.table(step, shown);
    var zeros = traj.zeros();
    var html = rows.map(function (p) {
      var isZero = zeros.some(function (z) { return Math.abs(z - p.rangeYd) < step / 2; });
      var cls = (p.mach < 1 ? "sub" : "") + (isZero ? " zerorow" : "");
      return "<tr" + (cls.trim() ? ' class="' + cls.trim() + '"' : "") + ">" +
        "<td>" + Math.round(p.rangeYd) + "</td>" +
        "<td>" + sgn(p.dropIn) + "</td>" +
        "<td>" + sgn(p.dropMoa()) + "</td>" +
        "<td>" + sgn(p.dropMil(), 2) + "</td>" +
        "<td>" + sgn(p.windageIn) + "</td>" +
        "<td>" + Math.round(p.velocityFps) + "</td>" +
        "<td>" + Math.round(p.energyFtlb) + "</td></tr>";
    }).join("");
    $("cardBody").innerHTML = html;
  }

  /* ------------------------------------------------------------- plumbing */

  function bump(id, dir) {
    var el = $(id);
    var step = parseFloat(el.step) || 1;
    var dp = STEP_DECIMALS[id] !== undefined ? STEP_DECIMALS[id] : 0;
    var v = (parseFloat(el.value) || 0) + dir * step;
    if (el.min !== "") v = Math.max(parseFloat(el.min), v);
    if (el.max !== "") v = Math.min(parseFloat(el.max), v);
    el.value = v.toFixed(dp);
    if (id === "target") targetByMode[mode] = el.value;
    recalc();
  }

  function showPanel(which) {
    ["setup","chart","card"].forEach(function (k) {
      $("panel-" + k).classList.toggle("hide", k !== which);
      $("tab-" + k).setAttribute("aria-selected", k === which ? "true" : "false");
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function wire() {
    document.querySelectorAll(".step").forEach(function (b) {
      b.addEventListener("click", function () {
        bump(b.dataset.step, parseInt(b.dataset.dir, 10));
      });
    });
    FIELDS.forEach(function (id) {
      var el = $(id);
      if (!el) return;
      el.addEventListener("input", function () {
        if (id === "target") targetByMode[mode] = el.value;
        recalc();
      });
      el.addEventListener("change", recalc);
    });
    $("preset").addEventListener("change", function () { applyPreset(); recalc(); });
    $("mount").addEventListener("change", function () {
      $("sight").value = parseFloat($("mount").value).toFixed(2);
      recalc();
    });
    ["zero","near","pbr"].forEach(function (k) {
      $("mode-" + k).addEventListener("click", function () { setMode(k); });
    });
    ["setup","chart","card"].forEach(function (k) {
      $("tab-" + k).addEventListener("click", function () { showPanel(k); });
    });
    window.addEventListener("resize", function () {
      if (lastTrajectory) renderChart(lastTrajectory);
    });
  }

  /* Offline is the whole point: ranges are usually where signal is not. */
  function registerSW() {
    var badge = $("netstate");
    badge.textContent = "";
    if (!("serviceWorker" in navigator)) return;
    /* Only claim to be offline-ready once the worker is actually in control.
     * Saying it before then is the kind of promise that gets discovered at a
     * range with no signal. */
    navigator.serviceWorker.register("sw.js").then(function (reg) {
      function check() {
        if (navigator.serviceWorker.controller || reg.active) {
          badge.textContent = "offline ready";
        }
      }
      check();
      reg.addEventListener("updatefound", function () {
        var w = reg.installing;
        if (w) w.addEventListener("statechange", check);
      });
      navigator.serviceWorker.addEventListener("controllerchange", check);
    }).catch(function () {
      badge.textContent = "";
    });
  }

  function installPrompt() {
    var deferred = null;
    window.addEventListener("beforeinstallprompt", function (e) {
      e.preventDefault(); deferred = e;
      $("install").classList.remove("hide");
    });
    $("install").addEventListener("click", function () {
      if (!deferred) return;
      deferred.prompt();
      deferred = null;
      $("install").classList.add("hide");
    });
    window.addEventListener("appinstalled", function () {
      $("install").classList.add("hide");
    });
  }

  populate();
  defaults();
  loadState();
  wire();
  setMode(mode);
  showPanel("setup");
  registerSW();
  installPrompt();
})();
