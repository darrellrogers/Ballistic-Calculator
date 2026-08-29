"""Emit golden values from the Python engine for the JavaScript port to match.

Run this after any change to ballistic_calculator/, then run tools/crosscheck.js.
The two engines exist because the phone app is Kivy and the web app is not;
this is what stops them drifting apart.

    python3 tools/make_golden.py > tools/golden.json
    node tools/crosscheck.js
"""

import json
import sys

sys.path.insert(0, ".")

from ballistic_calculator.atmosphere import Atmosphere
from ballistic_calculator.presets import PRESETS, build, load_names
from ballistic_calculator.solver import Solver

CONDITIONS = [
    dict(temp_f=59, pressure_inhg=29.92, humidity=0.0, altitude_ft=0),
    dict(temp_f=95, pressure_inhg=29.92, humidity=0.85, altitude_ft=0),
    dict(temp_f=20, pressure_inhg=30.40, humidity=0.30, altitude_ft=0),
    dict(temp_f=75, pressure_inhg=29.92, humidity=0.20, altitude_ft=6500),
    dict(temp_f=59, pressure_inhg=24.90, humidity=0.50, altitude_ft=0,
         pressure_is_station=True),
]
WINDS = [(0, 90), (10, 90), (15, 270), (8, 45), (12, 0)]
LOOKS = [0, 30, -30]
SAMPLE_RANGES = [0, 25, 50, 100, 200, 300, 400, 500, 600, 800]


def snapshot(traj):
    out = {
        "zeros": traj.zeros(),
        "apexRange": traj.max_ordinate()[0],
        "apexDrop": traj.max_ordinate()[1],
        "launchMoa": traj.launch_angle_moa,
        "transonic": traj.transonic_range(),
        "stability": traj.stability,
        "points": [],
    }
    for r in SAMPLE_RANGES:
        if r > traj.max_range_yd:
            continue
        p = traj.at(r)
        out["points"].append({
            "range": r, "drop": p.drop_in, "windage": p.windage_in,
            "velocity": p.velocity_fps, "time": p.time_s,
            "energy": p.energy_ftlb, "moa": p.drop_moa, "mil": p.drop_mil,
        })
    return out


def main():
    cases = []
    names = load_names()

    # Every preset at a standard zero, so no load is left unchecked.
    for i, name in enumerate(names):
        cond = CONDITIONS[i % len(CONDITIONS)]
        wind = WINDS[i % len(WINDS)]
        look = LOOKS[i % len(LOOKS)]
        atm = Atmosphere(**cond)
        load = build(name)
        solver = Solver(load, atm, wind_speed_mph=wind[0],
                        wind_angle_deg=wind[1], look_angle_deg=look)
        zero = 100 if load.muzzle_velocity < 1600 else 200
        cases.append({
            "label": "%s @ %d" % (name, zero),
            "preset": name, "mode": "zero", "target": zero, "maxRange": 600,
            "conditions": cond, "wind": wind, "look": look,
            "expect": snapshot(solver.solve(zero, 600)),
        })

    # A representative load driven hard across zeros, modes and conditions.
    probe = ".308 Win 168gr Federal GMM"
    for zero in (25, 50, 100, 113, 200, 300, 500):
        for cond in CONDITIONS:
            atm = Atmosphere(**cond)
            solver = Solver(build(probe), atm, wind_speed_mph=10,
                            wind_angle_deg=90)
            cases.append({
                "label": "%s @ %d / %sF %sft" % (probe, zero, cond["temp_f"],
                                                 cond["altitude_ft"]),
                "preset": probe, "mode": "zero", "target": zero, "maxRange": 800,
                "conditions": cond, "wind": (10, 90), "look": 0,
                "expect": snapshot(solver.solve(zero, 800)),
            })

    # The reverse solve and point blank range, which have their own searches.
    for name, near in ((".308 Win 168gr Federal GMM", 27), ("5.56 55gr M193", 50),
                       (".270 Win 130gr SST", 35)):
        solver = Solver(build(name), Atmosphere(**CONDITIONS[0]))
        cases.append({
            "label": "%s from near zero %d" % (name, near),
            "preset": name, "mode": "near", "target": near, "maxRange": 600,
            "conditions": CONDITIONS[0], "wind": (0, 90), "look": 0,
            "expect": snapshot(solver.solve_from_near_zero(near, 600)),
        })
    for name, vitals in ((".270 Win 130gr SST", 6), (".308 Win 168gr Federal GMM", 8),
                         ("5.56 55gr M193", 4)):
        solver = Solver(build(name), Atmosphere(**CONDITIONS[0]))
        near, far, pbr, traj = solver.point_blank_range(vitals, 600)
        snap = snapshot(traj)
        snap["maxPbr"] = pbr
        cases.append({
            "label": "%s PBR %d in" % (name, vitals),
            "preset": name, "mode": "pbr", "target": vitals, "maxRange": 600,
            "conditions": CONDITIONS[0], "wind": (0, 90), "look": 0,
            "expect": snap,
        })

    presets = {}
    for name, d in PRESETS.items():
        presets[name] = {
            "bc": d["bc"], "dragModel": d["drag_model"],
            "muzzleVelocity": d["muzzle_velocity"], "weightGr": d["weight_gr"],
            "sightHeight": d.get("sight_height", 1.5),
            "caliberIn": d.get("caliber_in"),
            "bulletLengthIn": d.get("bullet_length_in"),
            "twistIn": d.get("twist_in"),
        }
    json.dump({"presets": presets, "cases": cases}, sys.stdout)


if __name__ == "__main__":
    main()
