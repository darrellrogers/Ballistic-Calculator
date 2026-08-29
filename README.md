# Darrell's Ballistic Calculator

A ballistics calculator for the firing line. Give it a load and a zero, and it
tells you **both** the distances at which the bullet crosses your line of
sight — the near zero on the way up and the far zero on the way back down —
plus the full range card that goes with them.

Runs three ways from one set of physics: a **web app** that installs to any
phone's home screen and works offline, a **Kivy app** for Android and iOS, and
a **command line tool** for the desktop.

### Use it now

**https://darrellrogers.github.io/Ballistic-Calculator/**

Open it on your phone and add it to the home screen. It then works with no
signal at all, which matters because ranges are usually where signal is not.
Nothing to install, no account, no expiry, and it is identical on iPhone and
Android.

- **iPhone / iPad** — open in Safari, tap Share, then *Add to Home Screen*
- **Android** — open in Chrome, tap the *Add to home screen* prompt (or the
  menu, then *Install app*)

This is the version to send your friends. Just give them the link.

| Setup | Zeros | Range card |
|---|---|---|
| ![setup](docs/img/setup.png) | ![zeros](docs/img/zeros.png) | ![range card](docs/img/rangecard.png) |

## Why two zeros

A bullet leaves the barrel below your line of sight, because the scope sits
above the bore. The barrel is angled slightly up, so the bullet climbs across
the sight line, arcs over it, and falls back through it. That is two crossings,
not one.

This matters at the range for a practical reason: **you can confirm a long zero
on a short bay.** A .308 sighted in at 200 yards is also dead on at about 27
yards. If all you have is a 25 yard indoor lane, that near zero is how you check
your rifle. The app solves it in either direction — give it the far zero and it
finds the near one, or give it the near one you can actually shoot and it tells
you where the far zero lands.

## What it does

- **Both zeros** for any load, plus the maximum rise between them
- **Reverse solve** — "I'm dead on at 50, where am I dead on again?"
- **Maximum point blank range** — the sight-in that lets you hold dead centre
  as far out as possible for a given vital zone
- **Range card** in inches, MOA and MIL, with wind drift, velocity and energy
- **Conditions** — temperature, pressure, humidity, altitude, wind, and
  uphill/downhill shots handled properly rather than by the cosine rule
- **Spin drift** and gyroscopic stability where you supply the barrel twist
- 34 **preset factory loads** from .22 LR to .50 BMG, all editable
- Remembers your rifle between sessions
- **Completely offline.** No accounts, no network permission, no telemetry.

## Running it

Desktop GUI:

```bash
pip install -r requirements.txt && python3 main.py
```

The engine also has a command line front end, and that part needs no
dependencies at all — just Python:

```bash
python3 -m ballistic_calculator.cli --preset ".308 Win 168gr Federal GMM" --zero 200
```

```bash
python3 -m ballistic_calculator.cli --preset "5.56 55gr M193" --near-zero 50
```

```bash
python3 -m ballistic_calculator.cli --list
```

Tests:

```bash
python3 -m unittest discover -s tests -t .
```

## Building for phones

### Android

```bash
pip install buildozer cython && buildozer -v android debug
```

That drops an APK in `bin/`. Mail it to your friends, they enable "install
unknown apps" once, and it works. No store, no account, no expiry. The first
build downloads the Android SDK and NDK and takes a while; later ones are
minutes.

### iOS

```bash
pip install kivy-ios && toolchain build python3 kivy && toolchain create BallisticCalculator .
```

Then open the generated Xcode project and run it on a device.

**Distributing a native iOS build is the hard part, and that is Apple's rule,
not a limitation of this code:**

| How | What your friends need | Catch |
|---|---|---|
| Free sideload with Xcode | A Mac, plugged in | App stops working after **7 days** |
| TestFlight | Nothing, just a link | **Apple Developer account, $99/year** |
| App Store | Nothing | $99/year, plus review |

This is exactly why the web app exists. For handing the thing to friends who
carry iPhones, send them the link and skip all of the above.

## How accurate is it

The engine integrates the point-mass equations of motion with RK4, using the
standard G1 and G7 drag tables — the same ones JBM and the commercial solvers
use — so a BC printed on a box of ammo can be typed straight in.

It is checked against **Federal's own published ballistics** for the GM308M
168gr Match load, at every published distance:

| Range | Federal velocity | This app | Federal drop (200 yd zero) | This app |
|---|---|---|---|---|
| 100 yd | 2460 fps | 2460 | +2.1 in | +2.1 |
| 300 yd | 2103 fps | 2104 | −8.9 in | −8.9 |
| 500 yd | 1778 fps | 1780 | −51.5 in | −51.9 |

Velocity is within 0.1% at every distance and drop within half an inch at 500
yards. The atmospheric model is checked separately against a published
density-altitude correction. The numerics are converged: changing the
integration step by 100× moves the 1000 yard answer by 0.008 inches. All of
this is in `tests/test_ballistics.py`.

Deliberately **not** modelled: Coriolis and aerodynamic jump. Both are real but
below the noise inside 1000 yards, and both would need inputs (latitude, firing
azimuth) that do not earn their place on a phone screen at the bench.

## The part no software can do for you

**Muzzle velocity off the box is a test-barrel number, and it is not your
rifle.** A 16" barrel can run 200 fps slower than the 20" the box was written
for. Ballistic coefficients are advertised figures too. A solver is only as good
as what you feed it.

So: use this to get on paper and to know roughly where to hold. Then confirm on
paper at distance and true your muzzle velocity against what you actually see.
Every serious shooter does this, and the best software in the world does not
change it.

## Safety

This is a computational aid, nothing more. You are responsible for identifying
your target and what lies beyond it, for knowing your backstop, and for every
round you send. Never fire based on a calculated number you have not confirmed.

## Two engines, kept honest

The phone app is Python and the web app is JavaScript, so the physics exists
twice. That is a real risk — two implementations quietly drifting apart is how
you end up with an app that disagrees with itself about where your bullet goes.

So they are checked against each other mechanically:

```bash
python3 tools/make_golden.py > tools/golden.json && node tools/crosscheck.js
```

That runs 75 cases — every preset, plus one load driven hard across zeros,
altitudes, winds and inclines, plus the reverse-solve and point-blank searches
— and compares 5,428 individual values. They currently agree to floating-point
noise: the largest disagreement anywhere is 6 × 10⁻¹⁴ inches. Run it after
touching either engine.

The preset library is generated the same way, from the Python source:

```bash
python3 tools/make_presets.py
```

## Layout

```
main.py                       Kivy app for Android/iOS (presentation only)
ballistic_calculator/              the engine, pure standard-library Python
    solver.py                 equations of motion, zero and PBR solvers
    drag.py                   G1 and G7 drag tables
    atmosphere.py             air density and speed of sound
    presets.py                factory load library (source of truth)
    cli.py                    command line front end
docs/                         the web app, served by GitHub Pages
    ballistics.js             the engine again, ported and cross-checked
    presets.js                generated from presets.py
    app.js                    web front end
    sw.js                     service worker, makes it work offline
tools/                        cross-check and code generation
tests/test_ballistics.py      43 tests, including the published-data checks
buildozer.spec                Android packaging
```

If a number looks wrong, argue with `ballistic_calculator/solver.py` — the CLI will
reproduce it without launching anything.
