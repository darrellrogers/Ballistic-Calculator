/* Prove the JavaScript engine agrees with the Python one.
 *
 *   python3 tools/make_golden.py > tools/golden.json
 *   node tools/crosscheck.js
 *
 * The web app and the phone app ship different implementations of the same
 * physics. This is what stops them disagreeing about where your bullet goes.
 */
"use strict";

const fs = require("fs");
const path = require("path");
const B = require(path.join(__dirname, "..", "docs", "ballistics.js"));

const golden = JSON.parse(fs.readFileSync(path.join(__dirname, "golden.json"), "utf8"));

/* Tolerances are absolute and deliberately tight -- the two engines run the
 * same algorithm, so anything beyond floating-point noise is a porting bug,
 * not a modelling difference. */
const TOL = {
  zeros: 0.05,        // yards
  apexRange: 0.6,     // yards (apex sits on a 0.5 yd sample grid)
  apexDrop: 0.005,    // inches
  launchMoa: 0.01,
  transonic: 0.5,
  stability: 1e-10,
  maxPbr: 0.05,
  drop: 0.005,        // inches
  windage: 0.005,
  velocity: 0.05,     // fps
  time: 1e-5,         // seconds
  energy: 0.5,        // ft-lb
  moa: 0.01,
  mil: 0.005,
};

let checks = 0;
const failures = [];
const worst = {};

function cmp(label, field, got, want) {
  if (want === null || want === undefined) {
    if (got !== null && got !== undefined) {
      failures.push(`${label}: ${field} expected null, got ${got}`);
    }
    return;
  }
  if (got === null || got === undefined) {
    failures.push(`${label}: ${field} expected ${want}, got null`);
    return;
  }
  checks++;
  const d = Math.abs(got - want);
  if (!(worst[field] >= d)) worst[field] = d;
  if (d > TOL[field]) {
    failures.push(`${label}: ${field} got ${got}, python ${want} (off by ${d.toExponential(2)})`);
  }
}

for (const c of golden.cases) {
  const p = golden.presets[c.preset];
  const load = new B.Load({
    name: c.preset, bc: p.bc, dragModel: p.dragModel,
    muzzleVelocity: p.muzzleVelocity, weightGr: p.weightGr,
    sightHeight: p.sightHeight, caliberIn: p.caliberIn,
    bulletLengthIn: p.bulletLengthIn, twistIn: p.twistIn,
  });
  const atm = new B.Atmosphere({
    tempF: c.conditions.temp_f,
    pressureInHg: c.conditions.pressure_inhg,
    humidity: c.conditions.humidity,
    altitudeFt: c.conditions.altitude_ft,
    isStation: !!c.conditions.pressure_is_station,
  });
  const solver = new B.Solver(load, {
    atmosphere: atm, windSpeedMph: c.wind[0], windAngleDeg: c.wind[1],
    lookAngleDeg: c.look,
  });

  let traj, pbr = null;
  if (c.mode === "near") {
    traj = solver.solveFromNearZero(c.target, c.maxRange);
  } else if (c.mode === "pbr") {
    const r = solver.pointBlankRange(c.target, c.maxRange);
    traj = r.trajectory; pbr = r.maxPbr;
  } else {
    traj = solver.solve(c.target, c.maxRange);
  }

  const e = c.expect;
  const gz = traj.zeros();
  if (gz.length !== e.zeros.length) {
    failures.push(`${c.label}: found ${gz.length} zeros [${gz.map(z=>z.toFixed(1))}], python found ${e.zeros.length} [${e.zeros.map(z=>z.toFixed(1))}]`);
  } else {
    gz.forEach((z, i) => cmp(c.label, "zeros", z, e.zeros[i]));
  }

  const apex = traj.maxOrdinate();
  cmp(c.label, "apexRange", apex.rangeYd, e.apexRange);
  cmp(c.label, "apexDrop", apex.dropIn, e.apexDrop);
  cmp(c.label, "launchMoa", traj.launchAngleMoa(), e.launchMoa);
  cmp(c.label, "transonic", traj.transonicRange(), e.transonic);
  cmp(c.label, "stability", traj.stability, e.stability);
  if (e.maxPbr !== undefined) cmp(c.label, "maxPbr", pbr, e.maxPbr);

  for (const want of e.points) {
    const got = traj.at(want.range);
    const tag = `${c.label} @${want.range}yd`;
    cmp(tag, "drop", got.dropIn, want.drop);
    cmp(tag, "windage", got.windageIn, want.windage);
    cmp(tag, "velocity", got.velocityFps, want.velocity);
    cmp(tag, "time", got.timeS, want.time);
    cmp(tag, "energy", got.energyFtlb, want.energy);
    cmp(tag, "moa", got.dropMoa(), want.moa);
    cmp(tag, "mil", got.dropMil(), want.mil);
  }
}

console.log(`cross-checked ${golden.cases.length} cases, ${checks} values`);
console.log("largest disagreement per field:");
for (const k of Object.keys(worst).sort()) {
  const pct = (worst[k] / TOL[k] * 100).toFixed(1);
  console.log(`  ${k.padEnd(11)} ${worst[k].toExponential(2).padStart(10)}  (${pct}% of tolerance)`);
}
if (failures.length) {
  console.error(`\n${failures.length} FAILURES:`);
  failures.slice(0, 25).forEach(f => console.error("  " + f));
  process.exit(1);
}
console.log("\nOK -- JavaScript engine matches Python");
