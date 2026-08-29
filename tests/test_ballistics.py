"""Regression tests for the ballistics engine.

The important ones check against numbers published by somebody other than us:
Federal's own ballistics for the GM308M load, and the well known field zeros
(the USMC 36/300 battle zero, the 50/200 carbine zero) that generations of
shooters have confirmed on paper.  If a change breaks those, the change is
wrong.
"""

import math
import unittest

from ballistic_calculator.atmosphere import Atmosphere, STD_DENSITY
from ballistic_calculator.drag import DragTable
from ballistic_calculator.presets import PRESETS, build, load_names
from ballistic_calculator.solver import Load, Solver

# Federal Gold Medal Match GM308M, .308 Win 168gr Sierra MatchKing.
# G1 BC 0.462, 2650 fps, published at Army Standard Metro.
GM308M = dict(bc=0.462, muzzle_velocity=2650, weight_gr=168, drag_model="G1")
ARMY_METRO = dict(temp_f=59.0, pressure_inhg=29.5299, humidity=0.78,
                  altitude_ft=0.0, pressure_is_station=True)

FEDERAL_VELOCITY = {0: 2650, 100: 2460, 200: 2277, 300: 2103, 400: 1936, 500: 1778}
FEDERAL_ENERGY = {0: 2619, 100: 2257, 200: 1935, 300: 1650, 400: 1398, 500: 1179}
# Published trajectory for the 200 yard ("long range") sight-in.
FEDERAL_DROP_200ZERO = {50: 1.0, 100: 2.1, 300: -8.9, 400: -25.5, 500: -51.5}
# Published drift for a 10 mph full-value crosswind.
FEDERAL_DRIFT_10MPH = {100: 0.7, 200: 3.1, 300: 7.4, 400: 13.4, 500: 22.0}


class TestAtmosphere(unittest.TestCase):

    def test_standard_is_unity(self):
        atm = Atmosphere.standard()
        self.assertAlmostEqual(atm.density_ratio, 1.0, places=4)
        self.assertAlmostEqual(atm.density, STD_DENSITY, places=6)
        self.assertAlmostEqual(atm.sound_fps, 1116.45, delta=0.5)

    def test_altitude_correction_matches_published_ratio(self):
        # ShootersCalculator quotes G1 0.462 -> an "adjusted" 0.593 at
        # 5400 ft / 85 F / 20% RH with a 29.92 inHg sea-level pressure.
        atm = Atmosphere(85.0, 29.92, 0.20, 5400.0)
        self.assertAlmostEqual(0.462 / atm.density_ratio, 0.593, delta=0.005)

    def test_station_pressure_ignores_altitude(self):
        a = Atmosphere(59, 24.52, 0.0, 5400, pressure_is_station=True)
        b = Atmosphere(59, 24.52, 0.0, 0, pressure_is_station=True)
        self.assertAlmostEqual(a.density_ratio, b.density_ratio, places=9)

    def test_humid_air_is_less_dense(self):
        dry = Atmosphere(90, 29.92, 0.0)
        wet = Atmosphere(90, 29.92, 1.0)
        self.assertLess(wet.density, dry.density)

    def test_hot_air_is_less_dense(self):
        self.assertLess(Atmosphere(100).density, Atmosphere(20).density)

    def test_rejects_nonsense(self):
        with self.assertRaises(ValueError):
            Atmosphere(temp_f=500)
        with self.assertRaises(ValueError):
            Atmosphere(humidity=50)          # percent, not a fraction


class TestDragTables(unittest.TestCase):

    def test_interpolates_between_knots(self):
        g1 = DragTable("G1")
        self.assertAlmostEqual(g1(1.0), 0.4805, places=4)
        mid = g1(1.0125)
        self.assertTrue(0.4805 < mid < 0.5136)

    def test_clamps_outside_the_table(self):
        g7 = DragTable("G7")
        self.assertAlmostEqual(g7(-3.0), g7(0.0), places=6)
        self.assertAlmostEqual(g7(99.0), g7(5.0), places=6)

    def test_transonic_spike(self):
        # Both families peak in drag just past Mach 1; G7 spikes much harder.
        g1, g7 = DragTable("G1"), DragTable("G7")
        self.assertGreater(g1(1.4), g1(0.5))
        self.assertGreater(g7(1.05) / g7(0.5), 3.0)

    def test_unknown_model_rejected(self):
        with self.assertRaises(ValueError):
            DragTable("G9")


class TestAgainstFederalPublishedData(unittest.TestCase):
    """The load-bearing test: our engine versus the ammunition maker's own
    numbers."""

    def setUp(self):
        self.load = Load("GM308M", sight_height=1.5, **GM308M)
        self.atm = Atmosphere(**ARMY_METRO)

    def test_velocity_within_half_a_percent(self):
        traj = Solver(self.load, self.atm).solve(100, 600)
        for rng, expect in FEDERAL_VELOCITY.items():
            got = traj.at(rng).velocity_fps
            self.assertLess(abs(got - expect) / expect, 0.005,
                            "%d yd: got %.0f fps, Federal says %d" % (rng, got, expect))

    def test_energy_within_one_percent(self):
        traj = Solver(self.load, self.atm).solve(100, 600)
        for rng, expect in FEDERAL_ENERGY.items():
            got = traj.at(rng).energy_ftlb
            self.assertLess(abs(got - expect) / expect, 0.01,
                            "%d yd: got %.0f ft-lb, Federal says %d" % (rng, got, expect))

    def test_drop_within_half_an_inch(self):
        traj = Solver(self.load, self.atm).solve(200, 600)
        for rng, expect in FEDERAL_DROP_200ZERO.items():
            got = traj.at(rng).drop_in
            self.assertLess(abs(got - expect), 0.5,
                            "%d yd: got %+.1f in, Federal says %+.1f" % (rng, got, expect))

    def test_wind_drift_within_an_inch(self):
        solver = Solver(self.load, self.atm, wind_speed_mph=10, wind_angle_deg=90)
        traj = solver.solve(200, 600)
        for rng, expect in FEDERAL_DRIFT_10MPH.items():
            got = abs(traj.at(rng).windage_in)
            self.assertLess(abs(got - expect), 1.0,
                            "%d yd: got %.1f in, Federal says %.1f" % (rng, got, expect))


class TestZeros(unittest.TestCase):

    def setUp(self):
        self.load = Load("308", sight_height=1.5, **GM308M)
        self.solver = Solver(self.load)

    def test_far_zero_is_where_we_asked_for_it(self):
        for zero in (100, 200, 300, 400):
            traj = self.solver.solve(zero, 700)
            self.assertLess(abs(traj.at(zero).drop_in), 0.02,
                            "%d yd zero is not on the line of sight" % zero)

    def test_two_hundred_yard_zero_has_a_near_zero_in_the_high_twenties(self):
        traj = self.solver.solve(200, 600)
        near, far = traj.near_zero(), traj.far_zero()
        self.assertAlmostEqual(far, 200.0, delta=1.0)
        self.assertTrue(20.0 < near < 40.0, "near zero was %.1f yd" % near)

    def test_apex_sits_between_the_zeros(self):
        traj = self.solver.solve(200, 600)
        apex_r, apex_h = traj.max_ordinate()
        self.assertTrue(traj.near_zero() < apex_r < traj.far_zero())
        self.assertGreater(apex_h, 0.0)
        self.assertAlmostEqual(apex_h, 2.2, delta=0.3)

    def test_usmc_battle_zero(self):
        # A 36 yard zero on an AR is the well known "improved battle zero"
        # and is documented as putting the far zero right around 300.
        ar = build("5.56 55gr M193")
        traj = Solver(ar).solve(36, 500)
        self.assertAlmostEqual(traj.far_zero(), 300.0, delta=25.0)

    def test_fifty_yard_carbine_zero_lands_near_two_hundred(self):
        ar = build("5.56 55gr M193")
        traj = Solver(ar).solve(50, 400)
        self.assertTrue(200.0 < traj.far_zero() < 260.0,
                        "far zero was %.0f yd" % traj.far_zero())

    def test_near_zero_round_trips_to_the_far_zero(self):
        forward = self.solver.solve(200, 600)
        near = forward.near_zero()
        back = self.solver.solve_from_near_zero(near, 600)
        self.assertAlmostEqual(back.far_zero(), 200.0, delta=2.0)

    def test_higher_sight_pushes_the_near_zero_out(self):
        low = Solver(Load("a", sight_height=1.5, **GM308M)).solve(200, 400)
        high = Solver(Load("b", sight_height=2.6, **GM308M)).solve(200, 400)
        self.assertGreater(high.near_zero(), low.near_zero())

    def test_the_two_zeros_pinch_together_at_the_tangent(self):
        """Every rifle has one zero range where the trajectory just grazes the
        sight line.  Below it the far zero races away downrange, above it the
        near zero walks back toward the muzzle, and right at it the two
        crossings collapse onto each other with essentially no mid-range rise.
        For this carbine that happens near 113 yards."""
        ar = build("5.56 55gr M193", sight_height=2.6)
        tangent = Solver(ar).solve(113, 400)
        self.assertLess(tangent.max_ordinate()[1], 0.05)
        # Right at the tangent the two crossings collapse into one, and that
        # one must still be reported: the range we solved for is a zero.
        self.assertEqual([round(z) for z in tangent.zeros()], [113])
        self.assertIsNone(tangent.far_zero())

        # Either side of it, the pair spreads apart again.
        for zero in (50, 200):
            traj = Solver(ar).solve(zero, 500)
            self.assertGreater(traj.far_zero() - traj.near_zero(), 100.0)

    def test_near_zero_never_exceeds_the_far_zero(self):
        ar = build("5.56 55gr M193", sight_height=2.6)
        for zero in (25, 36, 50, 75, 100, 125, 150, 200, 300):
            traj = Solver(ar).solve(zero, 600)
            zeros = traj.zeros()
            self.assertEqual(sorted(zeros), zeros, "zeros out of order at %d" % zero)
            self.assertTrue(all(z >= 0 for z in zeros))

    def test_pushing_the_zero_out_pulls_the_near_zero_in(self):
        """Past the tangent the relationship inverts, which is exactly why the
        near zero is a useful confirmation distance: it moves the opposite way
        to the zero you dialled."""
        ar = build("5.56 55gr M193", sight_height=2.6)
        nears = [Solver(ar).solve(z, 600).near_zero() for z in (150, 200, 250, 300)]
        self.assertEqual(nears, sorted(nears, reverse=True), nears)

    def test_unreachable_zero_raises(self):
        slow = Load("subsonic", bc=0.2, muzzle_velocity=700, weight_gr=230)
        with self.assertRaises((RuntimeError, ValueError)):
            Solver(slow).zero_angle(-5)


class TestPointBlankRange(unittest.TestCase):

    def test_apex_equals_half_the_vital_zone(self):
        load = build(".270 Win 130gr SST")
        near, far, pbr, traj = Solver(load).point_blank_range(6.0, 500)
        self.assertAlmostEqual(traj.max_ordinate()[1], 3.0, delta=0.05)
        self.assertAlmostEqual(traj.at(pbr).drop_in, -3.0, delta=0.1)

    def test_max_pbr_is_past_the_far_zero(self):
        load = build(".270 Win 130gr SST")
        near, far, pbr, _ = Solver(load).point_blank_range(6.0, 500)
        self.assertLess(near, far)
        self.assertLess(far, pbr)

    def test_bigger_vital_zone_reaches_further(self):
        load = build(".308 Win 168gr Federal GMM")
        _, _, small, _ = Solver(load).point_blank_range(4.0, 600)
        _, _, big, _ = Solver(load).point_blank_range(10.0, 600)
        self.assertGreater(big, small)

    def test_rejects_zero_vital_zone(self):
        with self.assertRaises(ValueError):
            Solver(build(".308 Win 168gr Federal GMM")).point_blank_range(0)


class TestConditions(unittest.TestCase):

    def setUp(self):
        self.load = Load("308", sight_height=1.5, **GM308M)

    def test_thin_air_drops_less(self):
        sea = Solver(self.load, Atmosphere(59, 29.92, 0.5, 0)).solve(200, 600)
        alt = Solver(self.load, Atmosphere(59, 29.92, 0.5, 8000)).solve(200, 600)
        self.assertGreater(alt.at(600).drop_in, sea.at(600).drop_in)

    def test_uphill_and_downhill_both_hit_high(self):
        """The classic gotcha: a steep shot hits high whichever way it points,
        because only the component of gravity across the sight line matters."""
        level = Solver(self.load).solve(200, 500)
        up = Solver(self.load, look_angle_deg=30).solve(200, 500)
        down = Solver(self.load, look_angle_deg=-30).solve(200, 500)
        for incline in (up, down):
            self.assertGreater(incline.at(500).drop_in, level.at(500).drop_in)
        self.assertAlmostEqual(up.at(500).drop_in, down.at(500).drop_in, delta=1.5)

    def test_wind_from_the_right_pushes_left(self):
        right = Solver(self.load, wind_speed_mph=10, wind_angle_deg=90).solve(200, 500)
        left = Solver(self.load, wind_speed_mph=10, wind_angle_deg=270).solve(200, 500)
        self.assertLess(right.at(500).windage_in, 0.0)
        self.assertGreater(left.at(500).windage_in, 0.0)

    def test_headwind_barely_matters(self):
        none = Solver(self.load).solve(200, 500)
        head = Solver(self.load, wind_speed_mph=10, wind_angle_deg=0).solve(200, 500)
        self.assertLess(abs(head.at(500).drop_in - none.at(500).drop_in), 1.0)

    def test_windage_is_zeroed_at_the_zero_range(self):
        load = build(".308 Win 175gr SMK")          # has twist data, so spin drift
        traj = Solver(load).solve(200, 600)
        self.assertAlmostEqual(traj.at(200).windage_in, 0.0, delta=0.02)

    def test_spin_drift_goes_right_for_a_right_hand_twist(self):
        load = build(".308 Win 175gr SMK")
        traj = Solver(load).solve(100, 800)
        self.assertGreater(traj.at(800).windage_in, 0.0)


class TestNumerics(unittest.TestCase):

    def test_result_is_step_independent(self):
        load = Load("308", sight_height=1.5, **GM308M)
        coarse = Solver(load, step_ft=2.0).solve(200, 1000).at(1000).drop_in
        fine = Solver(load, step_ft=0.1).solve(200, 1000).at(1000).drop_in
        self.assertLess(abs(coarse - fine), 0.05)

    def test_interpolation_matches_sampled_points(self):
        traj = Solver(Load("308", sight_height=1.5, **GM308M)).solve(200, 500)
        for p in traj.points[::37]:
            self.assertAlmostEqual(traj.at(p.range_yd).drop_in, p.drop_in, places=6)

    def test_moa_and_mil_agree(self):
        traj = Solver(Load("308", sight_height=1.5, **GM308M)).solve(200, 600)
        p = traj.at(500)
        self.assertAlmostEqual(p.drop_moa / p.drop_mil, 3437.75 / 1000.0, places=3)

    def test_table_respects_its_step(self):
        traj = Solver(Load("308", sight_height=1.5, **GM308M)).solve(200, 600)
        rows = traj.table(50.0)
        self.assertEqual([round(r.range_yd) for r in rows[:4]], [0, 50, 100, 150])


class TestPresets(unittest.TestCase):

    def test_every_preset_builds_and_solves(self):
        for name in load_names():
            load = build(name)
            traj = Solver(load).solve(100, 300)
            self.assertGreater(len(traj.points), 10, name)
            self.assertTrue(math.isfinite(traj.at(200).drop_in), name)

    def test_faster_flatter_loads_drop_less(self):
        slow = Solver(build(".45-70 405gr")).solve(100, 300)
        fast = Solver(build(".270 Win 130gr SST")).solve(100, 300)
        self.assertGreater(fast.at(300).drop_in, slow.at(300).drop_in)

    def test_subsonic_stays_subsonic(self):
        traj = Solver(build(".300 BLK 220gr subsonic")).solve(100, 300)
        self.assertLess(traj.at(0).mach, 1.0)
        self.assertIsNone(traj.subsonic_range())

    def test_presets_carry_sane_values(self):
        for name, d in PRESETS.items():
            self.assertTrue(0.0 < d["bc"] < 1.5, name)
            self.assertTrue(300 <= d["muzzle_velocity"] <= 4500, name)
            self.assertIn(d["drag_model"], ("G1", "G7"), name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
