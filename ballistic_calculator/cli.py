"""Command line front end -- the same engine the phone app uses.

    python3 -m ballistic_calculator.cli --preset ".308 Win 168gr Federal GMM" --zero 200
    python3 -m ballistic_calculator.cli --near-zero 50 --preset "5.56 55gr M193"
    python3 -m ballistic_calculator.cli --pbr 6 --preset ".270 Win 130gr SST"
"""

import argparse
import sys

from .atmosphere import Atmosphere
from .presets import PRESETS, build, load_names
from .solver import Load, Solver

WIND_CLOCK = {0: "12 o'clock (head)", 90: "3 o'clock", 180: "6 o'clock (tail)",
              270: "9 o'clock"}


def _fmt_yd(v):
    return "--" if v is None else "%.0f yd" % v


def report(traj, solver, step_yd, max_range_yd, drift_unit="in"):
    load, atm = traj.load, traj.atmosphere
    out = []
    a = out.append

    a("")
    a("  %s" % load.name)
    a("  %s BC %.3f | %.0f fps | %.0f gr | sight %.2f in over bore"
      % (load.drag_model, load.bc, load.muzzle_velocity, load.weight_gr,
         load.sight_height))
    a("  %.0f F, %.2f inHg station, %.0f%% RH, %.0f ft  ->  air density %.1f%% "
      "of standard" % (atm.temp_f, atm.pressure_inhg, atm.humidity * 100,
                       atm.altitude_ft, atm.density_ratio * 100))
    if solver.wind_speed_mph:
        a("  wind %.0f mph from %s"
          % (solver.wind_speed_mph,
             WIND_CLOCK.get(int(solver.wind_angle_deg),
                            "%.0f deg" % solver.wind_angle_deg)))
    if solver.look_angle_deg:
        a("  look angle %+.0f deg" % solver.look_angle_deg)

    zeros = traj.zeros()
    apex_r, apex_h = traj.max_ordinate()
    a("")
    a("  ZEROS")
    if len(zeros) >= 2:
        a("    near zero      %s" % _fmt_yd(zeros[0]))
        a("    far zero       %s" % _fmt_yd(zeros[-1]))
    elif len(zeros) == 1:
        a("    single zero    %s" % _fmt_yd(zeros[0]))
        a("    (short zeros cross the sight line only once -- the bullet is")
        a("     still climbing when it gets there)")
    else:
        a("    none -- the bullet never reaches the line of sight")
    a("    max rise       %+.1f in at %s" % (apex_h, _fmt_yd(apex_r)))
    a("    bore angle     %.1f MOA above the sight line" % traj.launch_angle_moa)
    if traj.stability:
        note = "  <- marginal, expect a lower effective BC" if traj.stability < 1.4 else ""
        a("    stability Sg   %.2f%s" % (traj.stability, note))
    tr_r = traj.transonic_range()
    if tr_r:
        a("    goes transonic %s" % _fmt_yd(tr_r))

    a("")
    a("  %6s %9s %8s %8s %9s %8s %7s %8s"
      % ("range", "drop", "MOA", "MIL", "wind", "wind MOA", "vel", "energy"))
    a("  " + "-" * 68)
    for p in traj.table(step_yd, max_range_yd):
        a("  %5.0fy %8.1f\" %8.1f %8.2f %8.1f\" %8.1f %6.0f %7.0f"
          % (p.range_yd, p.drop_in, p.drop_moa, p.drop_mil,
             p.windage_in, p.windage_moa, p.velocity_fps, p.energy_ftlb))
    a("")
    a("  Drop is relative to the line of sight: positive is above your")
    a("  crosshair, negative is below.  Dial or hold the MOA/MIL value.")
    a("")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="ballistic-calculator",
        description="Ballistic zero and trajectory calculator.")
    g = ap.add_argument_group("load")
    g.add_argument("--preset", help="name from the built-in load library")
    g.add_argument("--list", action="store_true", help="list the presets and exit")
    g.add_argument("--bc", type=float, help="ballistic coefficient")
    g.add_argument("--drag", default="G1", choices=["G1", "G7", "g1", "g7"])
    g.add_argument("--mv", type=float, help="muzzle velocity, fps")
    g.add_argument("--weight", type=float, help="bullet weight, grains")
    g.add_argument("--sight-height", type=float, help="sight over bore, inches")

    g = ap.add_argument_group("zeroing (pick one)")
    g.add_argument("--zero", type=float, help="zero range in yards")
    g.add_argument("--near-zero", type=float,
                   help="known near zero; solves for the far zero")
    g.add_argument("--pbr", type=float, metavar="VITAL_IN",
                   help="maximum point blank range for this vital zone height")

    g = ap.add_argument_group("conditions")
    g.add_argument("--temp", type=float, default=59.0, help="deg F")
    g.add_argument("--pressure", type=float, default=29.92, help="inHg")
    g.add_argument("--station-pressure", action="store_true",
                   help="pressure is a station reading (Kestrel), not sea-level corrected")
    g.add_argument("--humidity", type=float, default=50.0, help="percent")
    g.add_argument("--altitude", type=float, default=0.0, help="feet")
    g.add_argument("--wind", type=float, default=0.0, help="mph")
    g.add_argument("--wind-angle", type=float, default=90.0,
                   help="degrees the wind blows FROM, clockwise from downrange")
    g.add_argument("--look-angle", type=float, default=0.0,
                   help="degrees uphill (+) or downhill (-)")

    g = ap.add_argument_group("output")
    g.add_argument("--max-range", type=float, default=600.0, help="yards")
    g.add_argument("--step", type=float, default=50.0, help="yards")

    args = ap.parse_args(argv)

    if args.list:
        for n in load_names():
            d = PRESETS[n]
            print("  %-34s %s BC %.3f  %.0f fps"
                  % (n, d["drag_model"], d["bc"], d["muzzle_velocity"]))
        return 0

    if args.preset:
        overrides = {}
        for key, val in (("bc", args.bc), ("muzzle_velocity", args.mv),
                         ("weight_gr", args.weight),
                         ("sight_height", args.sight_height)):
            if val is not None:
                overrides[key] = val
        try:
            load = build(args.preset, **overrides)
        except KeyError:
            print("no preset named %r; try --list" % args.preset, file=sys.stderr)
            return 2
    else:
        missing = [n for n, v in (("--bc", args.bc), ("--mv", args.mv),
                                  ("--weight", args.weight)) if v is None]
        if missing:
            print("need %s (or use --preset)" % ", ".join(missing), file=sys.stderr)
            return 2
        load = Load("custom", bc=args.bc, muzzle_velocity=args.mv,
                    weight_gr=args.weight, drag_model=args.drag,
                    sight_height=args.sight_height or 1.5)

    atm = Atmosphere(args.temp, args.pressure, args.humidity / 100.0,
                     args.altitude, pressure_is_station=args.station_pressure)
    solver = Solver(load, atm, wind_speed_mph=args.wind,
                    wind_angle_deg=args.wind_angle,
                    look_angle_deg=args.look_angle)

    try:
        if args.pbr:
            near, far, pbr, traj = solver.point_blank_range(args.pbr, args.max_range)
            print(report(traj, solver, args.step, args.max_range))
            print("  POINT BLANK RANGE for a %.1f in vital zone" % args.pbr)
            print("    sight in at    %s" % _fmt_yd(far))
            print("    hold dead on from the muzzle to %s" % _fmt_yd(pbr))
            print("")
        elif args.near_zero:
            traj = solver.solve_from_near_zero(args.near_zero, args.max_range)
            print(report(traj, solver, args.step, args.max_range))
        else:
            traj = solver.solve(args.zero or 100.0, args.max_range)
            print(report(traj, solver, args.step, args.max_range))
    except (ValueError, RuntimeError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
