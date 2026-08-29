/* Darrell's Ballistic Calculator -- ballistics engine.
 *
 * A direct port of ballistic_calculator/ (Python). The two implementations are
 * checked against each other over a grid of loads and conditions by
 * tools/crosscheck.js, and against Federal's published data by the Python
 * test suite. If you change the physics here, change it there too and re-run
 * the cross-check, or the phone app and the web app will quietly disagree.
 *
 * Units are imperial throughout because that is what is printed on the box:
 * yards, inches, feet per second, grains, inches of mercury, degrees F.
 */
(function (global) {
  "use strict";

  /* ---------------------------------------------------------------- drag */

  /* Cd vs Mach for the G1 (flat-base, blunt-ogive) and G7 (boat-tail,
   * long-ogive) standard projectiles -- the same McCoy tables the commercial
   * solvers use, so a BC printed on a box can be typed straight in. */
  var G1 = [
    [0.00,0.2629],[0.05,0.2558],[0.10,0.2487],[0.15,0.2413],[0.20,0.2344],
    [0.25,0.2278],[0.30,0.2214],[0.35,0.2155],[0.40,0.2104],[0.45,0.2061],
    [0.50,0.2032],[0.55,0.2020],[0.60,0.2034],[0.70,0.2165],[0.725,0.2230],
    [0.75,0.2313],[0.775,0.2417],[0.80,0.2546],[0.825,0.2706],[0.85,0.2901],
    [0.875,0.3136],[0.90,0.3415],[0.925,0.3734],[0.95,0.4084],[0.975,0.4448],
    [1.0,0.4805],[1.025,0.5136],[1.05,0.5427],[1.075,0.5677],[1.10,0.5883],
    [1.125,0.6053],[1.15,0.6191],[1.20,0.6393],[1.25,0.6518],[1.30,0.6589],
    [1.35,0.6621],[1.40,0.6625],[1.45,0.6607],[1.50,0.6573],[1.55,0.6528],
    [1.60,0.6474],[1.65,0.6413],[1.70,0.6347],[1.75,0.6280],[1.80,0.6210],
    [1.85,0.6141],[1.90,0.6072],[1.95,0.6003],[2.00,0.5934],[2.05,0.5867],
    [2.10,0.5804],[2.15,0.5743],[2.20,0.5685],[2.25,0.5630],[2.30,0.5577],
    [2.35,0.5527],[2.40,0.5481],[2.45,0.5438],[2.50,0.5397],[2.60,0.5325],
    [2.70,0.5264],[2.80,0.5211],[2.90,0.5168],[3.00,0.5133],[3.10,0.5105],
    [3.20,0.5084],[3.30,0.5067],[3.40,0.5054],[3.50,0.5040],[3.60,0.5030],
    [3.70,0.5022],[3.80,0.5016],[3.90,0.5010],[4.00,0.5006],[4.20,0.4998],
    [4.40,0.4995],[4.60,0.4992],[4.80,0.4990],[5.00,0.4988]
  ];

  var G7 = [
    [0.00,0.1198],[0.05,0.1197],[0.10,0.1196],[0.15,0.1194],[0.20,0.1193],
    [0.25,0.1194],[0.30,0.1194],[0.35,0.1194],[0.40,0.1193],[0.45,0.1193],
    [0.50,0.1194],[0.55,0.1193],[0.60,0.1194],[0.65,0.1197],[0.70,0.1202],
    [0.725,0.1207],[0.75,0.1215],[0.775,0.1226],[0.80,0.1242],[0.825,0.1266],
    [0.85,0.1306],[0.875,0.1368],[0.90,0.1464],[0.925,0.1660],[0.95,0.2054],
    [0.975,0.2993],[1.0,0.3803],[1.025,0.4015],[1.05,0.4043],[1.075,0.4034],
    [1.10,0.4014],[1.125,0.3987],[1.15,0.3955],[1.20,0.3884],[1.25,0.3810],
    [1.30,0.3732],[1.35,0.3657],[1.40,0.3580],[1.50,0.3440],[1.55,0.3376],
    [1.60,0.3315],[1.65,0.3260],[1.70,0.3209],[1.75,0.3160],[1.80,0.3117],
    [1.85,0.3078],[1.90,0.3042],[1.95,0.3010],[2.00,0.2980],[2.05,0.2951],
    [2.10,0.2922],[2.15,0.2892],[2.20,0.2864],[2.25,0.2835],[2.30,0.2807],
    [2.35,0.2779],[2.40,0.2752],[2.45,0.2725],[2.50,0.2697],[2.55,0.2670],
    [2.60,0.2643],[2.65,0.2615],[2.70,0.2588],[2.75,0.2561],[2.80,0.2533],
    [2.85,0.2506],[2.90,0.2479],[2.95,0.2451],[3.00,0.2424],[3.10,0.2368],
    [3.20,0.2313],[3.30,0.2258],[3.40,0.2205],[3.50,0.2154],[3.60,0.2106],
    [3.70,0.2060],[3.80,0.2017],[3.90,0.1975],[4.00,0.1935],[4.20,0.1861],
    [4.40,0.1793],[4.60,0.1730],[4.80,0.1672],[5.00,0.1618]
  ];

  var TABLES = { G1: G1, G7: G7 };

  function DragTable(name) {
    name = String(name || "G1").toUpperCase();
    var table = TABLES[name];
    if (!table) throw new Error("unknown drag function " + name);
    this.name = name;
    this.mach = table.map(function (r) { return r[0]; });
    this.cd = table.map(function (r) { return r[1]; });
  }

  DragTable.prototype.cdAt = function (mach) {
    var m = this.mach, c = this.cd, n = m.length;
    if (mach <= m[0]) return c[0];
    if (mach >= m[n - 1]) return c[n - 1];
    var lo = 0, hi = n - 1, mid;
    while (hi - lo > 1) {
      mid = (lo + hi) >> 1;
      if (m[mid] <= mach) lo = mid; else hi = mid;
    }
    var f = (mach - m[lo]) / (m[hi] - m[lo]);
    return c[lo] + f * (c[hi] - c[lo]);
  };

  /* ---------------------------------------------------------- atmosphere */

  var STD_DENSITY = 0.0764742;        /* lb/ft^3, ICAO sea level */
  var STD_PRESSURE_INHG = 29.92126;
  var R_DRY = 53.3524;                /* ft*lbf/(lb*degR) */
  var R_VAPOR = 85.7797;
  var INHG_TO_PSF = 70.7262;
  var MBAR_PER_INHG = 33.8639;

  function saturationVaporInHg(tempF) {
    var tc = (tempF - 32) / 1.8;
    var mbar = 6.1121 * Math.exp((18.678 - tc / 234.5) * (tc / (257.14 + tc)));
    return mbar / MBAR_PER_INHG;
  }

  function stationPressureInHg(seaLevelInHg, altitudeFt) {
    if (altitudeFt <= 0) return seaLevelInHg;
    return seaLevelInHg * Math.pow(1 - 6.8755856e-6 * altitudeFt, 5.2558797);
  }

  /* A weather app or METAR reports sea-level corrected pressure, so it needs
   * the altitude too. A Kestrel reports station pressure, which is the real
   * pressure where you stand -- pass isStation and altitude is ignored.
   * Confusing the two is worth several feet of drop at 1000 yards. */
  function Atmosphere(opts) {
    opts = opts || {};
    var tempF = opts.tempF === undefined ? 59 : +opts.tempF;
    var humidity = opts.humidity === undefined ? 0 : +opts.humidity;
    var altitudeFt = opts.altitudeFt === undefined ? 0 : +opts.altitudeFt;
    var pressure = opts.pressureInHg === undefined ? STD_PRESSURE_INHG
                                                   : +opts.pressureInHg;
    if (!(tempF >= -100 && tempF <= 160)) throw new Error("temperature out of range");
    if (!(humidity >= 0 && humidity <= 1)) throw new Error("humidity must be 0..1");

    this.tempF = tempF;
    this.humidity = humidity;
    this.altitudeFt = altitudeFt;
    this.pressureInHg = opts.isStation ? pressure
                                       : stationPressureInHg(pressure, altitudeFt);

    var tR = tempF + 459.67;
    var pVapor = Math.min(humidity * saturationVaporInHg(tempF), this.pressureInHg);
    var pDry = this.pressureInHg - pVapor;
    /* Humid air is lighter than dry: water vapour displaces heavier N2/O2,
     * hence the two-term partial-pressure sum. */
    this.density = pDry * INHG_TO_PSF / (R_DRY * tR)
                 + pVapor * INHG_TO_PSF / (R_VAPOR * tR);
    this.densityRatio = this.density / STD_DENSITY;
    this.soundFps = 49.0223 * Math.sqrt(tR);
  }

  /* -------------------------------------------------------------- solver */

  var GRAVITY = 32.174049;
  var FT_PER_YARD = 3.0;
  var IN_PER_FT = 12.0;
  var MOA_PER_RAD = 180 * 60 / Math.PI;
  var MIL_PER_RAD = 1000;
  var GRAIN_FT2_TO_FTLB = 450437.0;
  /* a = DRAG_K * rho * Cd * v^2 / BC, rho in lb/ft^3, BC in lb/in^2. The
   * constant folds in the standard reference area and the unit conversions. */
  var DRAG_K = Math.PI / 1152.0;
  var ANALYSIS_STEP_YD = 0.5;

  function Load(o) {
    if (!(o.bc > 0)) throw new Error("ballistic coefficient must be positive");
    if (!(o.muzzleVelocity > 0)) throw new Error("muzzle velocity must be positive");
    this.name = o.name || "Custom load";
    this.bc = +o.bc;
    this.muzzleVelocity = +o.muzzleVelocity;
    this.weightGr = +o.weightGr;
    this.dragModel = String(o.dragModel || "G1").toUpperCase();
    this.sightHeight = +o.sightHeight || 1.5;
    this.caliberIn = o.caliberIn || null;
    this.bulletLengthIn = o.bulletLengthIn || null;
    this.twistIn = o.twistIn || null;
    this.twistRight = o.twistRight === undefined ? true : !!o.twistRight;
  }

  /* Miller twist rule. Below about 1.4 the bullet is marginally stabilised
   * and its effective BC will be lower than advertised. */
  Load.prototype.stability = function (atm) {
    if (!(this.twistIn && this.caliberIn && this.bulletLengthIn)) return null;
    var d = this.caliberIn;
    var t = this.twistIn / d;
    var l = this.bulletLengthIn / d;
    var sg = 30 * this.weightGr / (t * t * Math.pow(d, 3) * l * (1 + l * l));
    sg *= Math.pow(this.muzzleVelocity / 2800, 1 / 3);
    if (atm && atm.densityRatio > 0) sg /= atm.densityRatio;
    return sg;
  };

  function Point(rangeYd, dropIn, windageIn, velocityFps, mach, timeS,
                 energyFtlb, verticalFps) {
    this.rangeYd = rangeYd;
    this.dropIn = dropIn;
    this.windageIn = windageIn;
    this.velocityFps = velocityFps;
    this.mach = mach;
    this.timeS = timeS;
    this.energyFtlb = energyFtlb;
    this.verticalFps = verticalFps;
  }

  Point.prototype._ang = function (inches, perRad) {
    if (this.rangeYd <= 0) return 0;
    return (inches / IN_PER_FT) / (this.rangeYd * FT_PER_YARD) * perRad;
  };
  Point.prototype.dropMoa = function () { return this._ang(this.dropIn, MOA_PER_RAD); };
  Point.prototype.dropMil = function () { return this._ang(this.dropIn, MIL_PER_RAD); };
  Point.prototype.windageMoa = function () { return this._ang(this.windageIn, MOA_PER_RAD); };
  Point.prototype.windageMil = function () { return this._ang(this.windageIn, MIL_PER_RAD); };

  function Trajectory(points, launchAngleRad, load, atm, zeroRangeYd, lookAngleDeg, sg) {
    this.points = points;
    this.launchAngleRad = launchAngleRad;
    this.load = load;
    this.atmosphere = atm;
    this.zeroRangeYd = zeroRangeYd;
    this.lookAngleDeg = lookAngleDeg;
    this.stability = sg;
    this._zeros = null;
  }

  Trajectory.prototype.launchAngleMoa = function () {
    return this.launchAngleRad * MOA_PER_RAD;
  };
  Trajectory.prototype.maxRangeYd = function () {
    return this.points.length ? this.points[this.points.length - 1].rangeYd : 0;
  };

  Trajectory.prototype.at = function (rangeYd) {
    var p = this.points, n = p.length;
    if (!n) throw new Error("empty trajectory");
    if (rangeYd <= p[0].rangeYd) return p[0];
    if (rangeYd >= p[n - 1].rangeYd) return p[n - 1];
    var lo = 0, hi = n - 1, mid;
    while (hi - lo > 1) {
      mid = (lo + hi) >> 1;
      if (p[mid].rangeYd <= rangeYd) lo = mid; else hi = mid;
    }
    var a = p[lo], b = p[hi];
    var span = b.rangeYd - a.rangeYd;
    var f = span <= 0 ? 0 : (rangeYd - a.rangeYd) / span;
    function L(u, v) { return u + f * (v - u); }
    return new Point(rangeYd, L(a.dropIn, b.dropIn), L(a.windageIn, b.windageIn),
      L(a.velocityFps, b.velocityFps), L(a.mach, b.mach), L(a.timeS, b.timeS),
      L(a.energyFtlb, b.energyFtlb), L(a.verticalFps, b.verticalFps));
  };

  Trajectory.prototype.table = function (stepYd, maxRangeYd) {
    var end = Math.min(maxRangeYd || this.maxRangeYd(), this.maxRangeYd());
    var rows = [];
    for (var r = 0; r <= end + 1e-9; r += stepYd) rows.push(this.at(r));
    return rows;
  };

  /* Every range at which the bullet crosses the line of sight. A rifle zeroed
   * past roughly 150 yards has two: the near zero on the way up and the far
   * zero coming back down. Those are the numbers that let you confirm a 200
   * yard zero on a 50 yard range. */
  Trajectory.prototype.zeros = function () {
    if (this._zeros) return this._zeros;
    var found = [], p = this.points, i, a, b, span, f;
    for (i = 0; i < p.length - 1; i++) {
      a = p[i]; b = p[i + 1];
      if (a.dropIn === 0 && a.rangeYd > 0) {
        found.push(a.rangeYd);
      } else if ((a.dropIn < 0) !== (b.dropIn < 0)) {
        span = b.dropIn - a.dropIn;
        f = span === 0 ? 0 : -a.dropIn / span;
        found.push(a.rangeYd + f * (b.rangeYd - a.rangeYd));
      }
    }
    /* Collapse a tangent touch that registers as two crossings. */
    var merged = [];
    for (i = 0; i < found.length; i++) {
      if (!merged.length || found[i] - merged[merged.length - 1] > 1.0) {
        merged.push(found[i]);
      }
    }
    /* At the tangent zero the curve can sit a few ten-thousandths of an inch
     * low for its whole flight and register nothing. The range we solved for
     * is a zero by construction, so put it back. */
    if (this.zeroRangeYd != null) {
      var self = this;
      var near = merged.some(function (z) {
        return Math.abs(z - self.zeroRangeYd) < 1.0;
      });
      if (!near) { merged.push(this.zeroRangeYd); merged.sort(function (x, y) { return x - y; }); }
    }
    this._zeros = merged;
    return merged;
  };

  Trajectory.prototype.nearZero = function () {
    var z = this.zeros(); return z.length ? z[0] : null;
  };
  Trajectory.prototype.farZero = function () {
    var z = this.zeros(); return z.length > 1 ? z[z.length - 1] : null;
  };

  /* Highest point above the line of sight -- what decides whether you clip
   * the berm or shoot over a deer's back at mid range. */
  Trajectory.prototype.maxOrdinate = function () {
    var best = this.points[0];
    for (var i = 1; i < this.points.length; i++) {
      if (this.points[i].dropIn > best.dropIn) best = this.points[i];
    }
    return { rangeYd: best.rangeYd, dropIn: best.dropIn };
  };

  Trajectory.prototype._machCrossing = function (mach) {
    var p = this.points, a, b, span, f;
    for (var i = 0; i < p.length - 1; i++) {
      a = p[i]; b = p[i + 1];
      if (a.mach >= mach && b.mach < mach) {
        span = b.mach - a.mach;
        f = span === 0 ? 0 : (mach - a.mach) / span;
        return a.rangeYd + f * (b.rangeYd - a.rangeYd);
      }
    }
    return null;
  };
  Trajectory.prototype.transonicRange = function () { return this._machCrossing(1.2); };
  Trajectory.prototype.subsonicRange = function () { return this._machCrossing(1.0); };

  /* Coordinates are in the line-of-sight frame:
   *   x along the sight line, y perpendicular to it, z horizontal right.
   * Gravity is still vertical in the real world, so on an inclined shot it
   * splits into a component along the sight line and a smaller one across it.
   * That smaller one is why steep shots hit high -- and why this is more
   * correct than the old cosine "rifleman's rule". */
  function Solver(load, opts) {
    opts = opts || {};
    this.load = load;
    this.atmosphere = opts.atmosphere || new Atmosphere();
    this.drag = new DragTable(load.dragModel);
    this.windSpeedMph = opts.windSpeedMph || 0;
    this.windAngleDeg = opts.windAngleDeg === undefined ? 90 : opts.windAngleDeg;
    this.lookAngleDeg = opts.lookAngleDeg || 0;
    this.stepFt = opts.stepFt || 1.0;
    this.maxTimeS = opts.maxTimeS || 15.0;

    this._k = DRAG_K * this.atmosphere.density / load.bc;
    this._sound = this.atmosphere.soundFps;
    this._sg = load.stability(this.atmosphere);
    this._spinSign = load.twistRight ? 1 : -1;

    var look = this.lookAngleDeg * Math.PI / 180;
    this._gx = -GRAVITY * Math.sin(look);
    this._gy = -GRAVITY * Math.cos(look);

    /* Wind angle is the direction the wind blows FROM, clockwise from
     * downrange: 0 = headwind, 90 = from 3 o'clock, 270 = from 9 o'clock. */
    var w = this.windSpeedMph * 5280 / 3600;
    var wa = this.windAngleDeg * Math.PI / 180;
    this._wind = [-w * Math.cos(wa) * Math.cos(look),
                  -w * Math.cos(wa) * Math.sin(look),
                  -w * Math.sin(wa)];
  }

  /* Litz's empirical spin drift, inches. Positive right for a right twist. */
  Solver.prototype._spinDriftIn = function (t) {
    if (this._sg == null || t <= 0) return 0;
    return this._spinSign * 1.25 * (this._sg + 1.2) * Math.pow(t, 1.83);
  };

  Solver.prototype._accel = function (vx, vy, vz, out) {
    var rx = vx - this._wind[0], ry = vy - this._wind[1], rz = vz - this._wind[2];
    var speed = Math.sqrt(rx * rx + ry * ry + rz * rz);
    if (speed <= 0) { out[0] = this._gx; out[1] = this._gy; out[2] = 0; return out; }
    /* Drag opposes velocity relative to the air and scales with v^2, so the
     * vector form is -k*Cd*|v|*v; the extra |v| is `speed`. */
    var f = this._k * this.drag.cdAt(speed / this._sound) * speed;
    out[0] = -f * rx + this._gx;
    out[1] = -f * ry + this._gy;
    out[2] = -f * rz;
    return out;
  };

  Solver.prototype._integrate = function (launchAngle, maxRangeYd, sampleStepYd) {
    var load = this.load;
    var maxRangeFt = maxRangeYd * FT_PER_YARD;
    var v0 = load.muzzleVelocity;
    var x = 0, y = -load.sightHeight / IN_PER_FT, z = 0;
    var vx = v0 * Math.cos(launchAngle), vy = v0 * Math.sin(launchAngle), vz = 0;
    var t = 0;
    var points = [];
    var nextSample = 0;
    var a1 = [0,0,0], a2 = [0,0,0], a3 = [0,0,0], a4 = [0,0,0];

    function emit() {
      var speed = Math.sqrt(vx * vx + vy * vy + vz * vz);
      points.push(new Point(x / FT_PER_YARD, y * IN_PER_FT, z * IN_PER_FT,
        speed, speed / self._sound, t,
        load.weightGr * speed * speed / GRAIN_FT2_TO_FTLB, vy));
    }
    var self = this;

    if (sampleStepYd) { emit(); nextSample = sampleStepYd; }

    while (x < maxRangeFt && t < this.maxTimeS) {
      var speed = Math.sqrt(vx * vx + vy * vy + vz * vz);
      if (speed < 1) break;
      var dt = this.stepFt / speed;

      this._accel(vx, vy, vz, a1);
      this._accel(vx + 0.5*dt*a1[0], vy + 0.5*dt*a1[1], vz + 0.5*dt*a1[2], a2);
      this._accel(vx + 0.5*dt*a2[0], vy + 0.5*dt*a2[1], vz + 0.5*dt*a2[2], a3);
      this._accel(vx + dt*a3[0], vy + dt*a3[1], vz + dt*a3[2], a4);

      var ax = (a1[0] + 2*a2[0] + 2*a3[0] + a4[0]) / 6;
      var ay = (a1[1] + 2*a2[1] + 2*a3[1] + a4[1]) / 6;
      var az = (a1[2] + 2*a2[2] + 2*a3[2] + a4[2]) / 6;

      x += vx * dt + 0.5 * ax * dt * dt;
      y += vy * dt + 0.5 * ay * dt * dt;
      z += vz * dt + 0.5 * az * dt * dt;
      vx += ax * dt; vy += ay * dt; vz += az * dt;
      t += dt;

      if (sampleStepYd) {
        while (nextSample <= maxRangeYd && x / FT_PER_YARD >= nextSample) {
          emit(); nextSample += sampleStepYd;
        }
      } else {
        emit();
      }
    }
    return points;
  };

  /* Add spin drift, then remove whatever the sight already cancels. The rifle
   * is zeroed in still air, so only the spin term is referenced -- not the
   * crosswind, which is what you are trying to read. */
  Solver.prototype._applyWindage = function (points, zeroRangeYd) {
    var offset = 0, i, a, b, span, f;
    if (zeroRangeYd != null && this._sg != null) {
      for (i = 0; i < points.length - 1; i++) {
        a = points[i]; b = points[i + 1];
        if (b.rangeYd >= zeroRangeYd) {
          span = b.rangeYd - a.rangeYd;
          f = span <= 0 ? 0 : (zeroRangeYd - a.rangeYd) / span;
          offset = this._spinDriftIn(a.timeS + f * (b.timeS - a.timeS));
          break;
        }
      }
    }
    for (i = 0; i < points.length; i++) {
      points[i].windageIn += this._spinDriftIn(points[i].timeS) - offset;
    }
    return points;
  };

  Solver.prototype._dropAt = function (launchAngle, rangeYd) {
    var pts = this._integrate(launchAngle, rangeYd + 1.0, null);
    if (!pts.length) return -this.load.sightHeight;
    for (var i = 0; i < pts.length - 1; i++) {
      var a = pts[i], b = pts[i + 1];
      if (b.rangeYd >= rangeYd) {
        var span = b.rangeYd - a.rangeYd;
        var f = span <= 0 ? 0 : (rangeYd - a.rangeYd) / span;
        return a.dropIn + f * (b.dropIn - a.dropIn);
      }
    }
    return pts[pts.length - 1].dropIn;
  };

  /* Secant iteration. Drop is very nearly linear in launch angle over the
   * range that matters, so this converges in four or five passes. */
  Solver.prototype.zeroAngle = function (zeroRangeYd, tolIn, maxIter) {
    tolIn = tolIn || 0.002; maxIter = maxIter || 40;
    if (!(zeroRangeYd > 0)) throw new Error("zero range must be positive");
    var a0 = Math.atan2(this.load.sightHeight / IN_PER_FT, zeroRangeYd * FT_PER_YARD);
    var f0 = this._dropAt(a0, zeroRangeYd);
    var a1 = a0 + Math.max(Math.abs(f0), 1.0) / IN_PER_FT / (zeroRangeYd * FT_PER_YARD);
    var f1 = this._dropAt(a1, zeroRangeYd);
    var lim = 45 * Math.PI / 180;
    for (var i = 0; i < maxIter; i++) {
      if (Math.abs(f1) < tolIn) return a1;
      var denom = f1 - f0;
      if (Math.abs(denom) < 1e-12) break;
      var a2 = a1 - f1 * (a1 - a0) / denom;
      a2 = Math.max(-lim, Math.min(lim, a2));
      a0 = a1; f0 = f1; a1 = a2; f1 = this._dropAt(a2, zeroRangeYd);
    }
    if (Math.abs(f1) > 1.0) {
      throw new Error("could not find a " + zeroRangeYd + " yd zero -- the bullet "
        + "may not reach that far with this muzzle velocity and BC");
    }
    return a1;
  };

  Solver.prototype._build = function (angle, maxRangeYd, zeroRangeYd) {
    var pts = this._integrate(angle, maxRangeYd, ANALYSIS_STEP_YD);
    this._applyWindage(pts, zeroRangeYd);
    return new Trajectory(pts, angle, this.load, this.atmosphere, zeroRangeYd,
                          this.lookAngleDeg, this._sg);
  };

  Solver.prototype.solve = function (zeroRangeYd, maxRangeYd) {
    maxRangeYd = maxRangeYd || 1000;
    return this._build(this.zeroAngle(zeroRangeYd), maxRangeYd, zeroRangeYd);
  };

  /* The backwards question, and the one asked most on a short range: if I am
   * dead on at 50, where am I dead on again out there? Raising the launch
   * angle moves the near zero closer, so bisection is bulletproof. */
  Solver.prototype.solveFromNearZero = function (nearZeroYd, maxRangeYd, tolYd, maxIter) {
    maxRangeYd = maxRangeYd || 1000; tolYd = tolYd || 0.02; maxIter = maxIter || 80;
    if (!(nearZeroYd > 0)) throw new Error("near zero must be positive");
    var self = this;
    function firstCrossing(angle) {
      var pts = self._integrate(angle, maxRangeYd, 0.5);
      for (var i = 0; i < pts.length - 1; i++) {
        var a = pts[i], b = pts[i + 1];
        if (a.dropIn < 0 && b.dropIn >= 0) {
          var span = b.dropIn - a.dropIn;
          var f = span === 0 ? 0 : -a.dropIn / span;
          return a.rangeYd + f * (b.rangeYd - a.rangeYd);
        }
      }
      return null;
    }
    var lo = 0, hi = 5 * Math.PI / 180;
    if (firstCrossing(hi) == null) {
      throw new Error("bullet never reaches the line of sight; check the sight "
        + "height and muzzle velocity");
    }
    var best = hi;
    for (var i = 0; i < maxIter; i++) {
      var mid = 0.5 * (lo + hi);
      var fc = firstCrossing(mid);
      if (fc == null) { lo = mid; continue; }
      best = mid;
      if (Math.abs(fc - nearZeroYd) < tolYd) break;
      if (fc > nearZeroYd) lo = mid; else hi = mid;
    }
    var traj = this._build(best, maxRangeYd, null);
    traj.zeroRangeYd = traj.farZero() != null ? traj.farZero() : nearZeroYd;
    this._applyWindage(traj.points, traj.zeroRangeYd);
    traj._zeros = null;
    return traj;
  };

  /* Hold dead centre and the bullet never rises or falls more than half the
   * vital zone, muzzle to maxPbr. The sight-in hunters actually want. */
  Solver.prototype.pointBlankRange = function (vitalZoneIn, maxRangeYd, tolIn, maxIter) {
    maxRangeYd = maxRangeYd || 1000; tolIn = tolIn || 0.005; maxIter = maxIter || 60;
    if (!(vitalZoneIn > 0)) throw new Error("vital zone must be positive");
    var half = vitalZoneIn / 2;
    var lo = 0, hi = 3 * Math.PI / 180, angle = hi, pts, apex, i, j;
    for (i = 0; i < maxIter; i++) {
      angle = 0.5 * (lo + hi);
      pts = this._integrate(angle, maxRangeYd, 1.0);
      apex = -1e9;
      for (j = 0; j < pts.length; j++) if (pts[j].dropIn > apex) apex = pts[j].dropIn;
      if (Math.abs(apex - half) < tolIn) break;
      if (apex < half) lo = angle; else hi = angle;
    }
    var traj = this._build(angle, maxRangeYd, null);
    var zs = traj.zeros();
    var far = zs.length > 1 ? zs[zs.length - 1] : null;
    traj.zeroRangeYd = far;
    var maxPbr = null;
    for (i = 0; i < traj.points.length - 1; i++) {
      var a = traj.points[i], b = traj.points[i + 1];
      if (a.dropIn >= -half && b.dropIn < -half) {
        var span = b.dropIn - a.dropIn;
        var f = span === 0 ? 0 : (-half - a.dropIn) / span;
        maxPbr = a.rangeYd + f * (b.rangeYd - a.rangeYd);
        break;
      }
    }
    return { nearZero: zs.length ? zs[0] : null, farZero: far,
             maxPbr: maxPbr, trajectory: traj };
  };

  var API = {
    DragTable: DragTable, Atmosphere: Atmosphere, Load: Load,
    Solver: Solver, Trajectory: Trajectory, Point: Point,
    STD_DENSITY: STD_DENSITY, MOA_PER_RAD: MOA_PER_RAD,
    stationPressureInHg: stationPressureInHg,
    saturationVaporInHg: saturationVaporInHg
  };

  if (typeof module !== "undefined" && module.exports) module.exports = API;
  else global.Ballistics = API;
})(typeof self !== "undefined" ? self : this);
