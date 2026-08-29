"""Point-mass trajectory solver, zero finder, and point-blank-range solver.

Coordinates are in the *line-of-sight* frame, which is what makes inclined
shots fall out for free:

    x  along the line of sight, positive downrange
    y  perpendicular to the line of sight, positive up
    z  horizontal, positive right

Gravity is still vertical in the real world, so on an uphill or downhill shot
it splits into a component along the sight line and a smaller one across it.
That smaller perpendicular component is the whole reason a steep shot hits high
-- and it is why this is more correct than the old "rifleman's rule" of
multiplying range by cosine.

The bullet starts at y = -sight_height (the bore sits below the scope) and the
solver picks the launch angle that brings it back to y = 0 at the zero range.
"""

import math

from .atmosphere import Atmosphere
from .drag import DragTable

GRAVITY = 32.174049          # ft/s^2
FT_PER_YARD = 3.0
INCHES_PER_FT = 12.0
MOA_PER_RAD = 180.0 * 60.0 / math.pi        # 3437.75
MIL_PER_RAD = 1000.0
GRAIN_FT2_TO_FTLB = 450437.0

# Drag deceleration is  a = _DRAG_K * rho * Cd(mach) * v^2 / BC,
# with rho in lb/ft^3, v in ft/s and BC in lb/in^2.  The constant collapses the
# standard projectile's reference area (pi*d^2/4), the in^2 -> ft^2 conversion
# and the lb -> slug conversion; g cancels out of the last two.
_DRAG_K = math.pi / 1152.0


class TrajectoryPoint:
    """One row of the solution."""

    __slots__ = ("range_yd", "drop_in", "windage_in", "velocity_fps",
                 "mach", "time_s", "energy_ftlb", "vertical_fps")

    def __init__(self, range_yd, drop_in, windage_in, velocity_fps, mach,
                 time_s, energy_ftlb, vertical_fps):
        self.range_yd = range_yd
        self.drop_in = drop_in
        self.windage_in = windage_in
        self.velocity_fps = velocity_fps
        self.mach = mach
        self.time_s = time_s
        self.energy_ftlb = energy_ftlb
        self.vertical_fps = vertical_fps

    def _ang(self, inches, per_rad):
        if self.range_yd <= 0.0:
            return 0.0
        return (inches / INCHES_PER_FT) / (self.range_yd * FT_PER_YARD) * per_rad

    @property
    def drop_moa(self):
        return self._ang(self.drop_in, MOA_PER_RAD)

    @property
    def drop_mil(self):
        return self._ang(self.drop_in, MIL_PER_RAD)

    @property
    def windage_moa(self):
        return self._ang(self.windage_in, MOA_PER_RAD)

    @property
    def windage_mil(self):
        return self._ang(self.windage_in, MIL_PER_RAD)

    def __repr__(self):
        return "<%.0f yd  %+.1f in  %.0f fps  %.2f s>" % (
            self.range_yd, self.drop_in, self.velocity_fps, self.time_s)


class Load:
    """A cartridge/rifle combination -- everything that does not change
    between shots at the range."""

    def __init__(self, name, bc, muzzle_velocity, weight_gr,
                 drag_model="G1", sight_height=1.5, caliber_in=None,
                 bullet_length_in=None, twist_in=None, twist_right=True):
        if bc <= 0:
            raise ValueError("ballistic coefficient must be positive")
        if muzzle_velocity <= 0:
            raise ValueError("muzzle velocity must be positive")
        self.name = name
        self.bc = float(bc)
        self.muzzle_velocity = float(muzzle_velocity)
        self.weight_gr = float(weight_gr)
        self.drag_model = drag_model.upper()
        self.sight_height = float(sight_height)     # inches, scope centre over bore
        self.caliber_in = caliber_in
        self.bullet_length_in = bullet_length_in
        self.twist_in = twist_in                    # inches per turn, None = skip spin drift
        self.twist_right = twist_right

    def stability(self, atmosphere):
        """Miller twist-rule gyroscopic stability factor, or None if the
        bullet's dimensions were not supplied.

        Sg below about 1.4 means the bullet is marginally stabilised and its
        effective BC will be lower than advertised; below 1.0 it is tumbling.
        """
        if not (self.twist_in and self.caliber_in and self.bullet_length_in):
            return None
        d = self.caliber_in
        t = self.twist_in / d                       # twist in calibers
        l = self.bullet_length_in / d               # length in calibers
        sg = 30.0 * self.weight_gr / (t * t * d ** 3 * l * (1.0 + l * l))
        # Miller's velocity and atmosphere corrections.
        sg *= (self.muzzle_velocity / 2800.0) ** (1.0 / 3.0)
        if atmosphere is not None and atmosphere.density_ratio > 0:
            sg /= atmosphere.density_ratio
        return sg


class Trajectory:
    """A solved trajectory: densely sampled points plus the questions people
    actually ask of them.

    ``points`` is sampled every ``ANALYSIS_STEP_YD`` so that zeros and the
    apex can be located precisely.  Use :meth:`table` to get the coarse rows
    you would actually print on a range card.
    """

    ANALYSIS_STEP_YD = 0.5

    def __init__(self, points, launch_angle_rad, load, atmosphere,
                 zero_range_yd, look_angle_deg, stability=None):
        self.points = points
        self.launch_angle_rad = launch_angle_rad
        self.load = load
        self.atmosphere = atmosphere
        self.zero_range_yd = zero_range_yd
        self.look_angle_deg = look_angle_deg
        self.stability = stability
        self._zeros = None

    @property
    def launch_angle_moa(self):
        return self.launch_angle_rad * MOA_PER_RAD

    @property
    def max_range_yd(self):
        return self.points[-1].range_yd if self.points else 0.0

    def at(self, range_yd):
        """Linearly interpolate a point at an arbitrary range."""
        pts = self.points
        if not pts:
            raise RuntimeError("empty trajectory")
        if range_yd <= pts[0].range_yd:
            return pts[0]
        if range_yd >= pts[-1].range_yd:
            return pts[-1]
        lo, hi = 0, len(pts) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if pts[mid].range_yd <= range_yd:
                lo = mid
            else:
                hi = mid
        a, b = pts[lo], pts[hi]
        span = b.range_yd - a.range_yd
        f = 0.0 if span <= 0 else (range_yd - a.range_yd) / span
        lerp = lambda u, v: u + f * (v - u)
        return TrajectoryPoint(
            range_yd,
            lerp(a.drop_in, b.drop_in),
            lerp(a.windage_in, b.windage_in),
            lerp(a.velocity_fps, b.velocity_fps),
            lerp(a.mach, b.mach),
            lerp(a.time_s, b.time_s),
            lerp(a.energy_ftlb, b.energy_ftlb),
            lerp(a.vertical_fps, b.vertical_fps),
        )

    def table(self, step_yd=25.0, max_range_yd=None):
        """Range-card rows every ``step_yd``."""
        end = min(max_range_yd or self.max_range_yd, self.max_range_yd)
        rows, r = [], 0.0
        while r <= end + 1e-9:
            rows.append(self.at(r))
            r += step_yd
        return rows

    # -- the questions ------------------------------------------------------

    def zeros(self):
        """Every range at which the bullet crosses the line of sight.

        A rifle sighted in past about 150 yards has two: the *near zero* on the
        way up and the *far zero* on the way back down.  These are the two
        numbers that let you confirm a 200 yard zero on a 50 yard range.

        A short zero (roughly 100 yards and in) has only one crossing, because
        the bullet is still climbing when it reaches the line of sight and the
        apex falls essentially on top of the zero.
        """
        if self._zeros is not None:
            return self._zeros
        found = []
        for a, b in zip(self.points, self.points[1:]):
            if a.drop_in == 0.0 and a.range_yd > 0.0:
                found.append(a.range_yd)
            elif (a.drop_in < 0.0) != (b.drop_in < 0.0):
                span = b.drop_in - a.drop_in
                f = 0.0 if span == 0 else -a.drop_in / span
                found.append(a.range_yd + f * (b.range_yd - a.range_yd))
        # Collapse a tangent touch that numerically registers as two crossings.
        merged = []
        for z in found:
            if not merged or z - merged[-1] > 1.0:
                merged.append(z)

        # At the tangent zero -- the one range where the trajectory just grazes
        # the sight line -- the curve can sit a few ten-thousandths of an inch
        # low for its whole flight and register no crossing at all.  The range
        # we solved for is a zero by construction, so put it back.
        if self.zero_range_yd is not None:
            if not any(abs(z - self.zero_range_yd) < 1.0 for z in merged):
                merged.append(self.zero_range_yd)
                merged.sort()

        self._zeros = merged
        return merged

    def near_zero(self):
        z = self.zeros()
        return z[0] if z else None

    def far_zero(self):
        z = self.zeros()
        return z[-1] if len(z) > 1 else None

    def max_ordinate(self):
        """Highest point above the line of sight, and the range it happens at.

        This is the number that decides whether you clip the top of the berm
        or shoot over a deer's back at mid range.  It lands at roughly 55-60%
        of the far zero distance.
        """
        best = max(self.points, key=lambda p: p.drop_in)
        return best.range_yd, best.drop_in

    def _mach_crossing(self, mach):
        for a, b in zip(self.points, self.points[1:]):
            if a.mach >= mach > b.mach:
                span = b.mach - a.mach
                f = 0.0 if span == 0 else (mach - a.mach) / span
                return a.range_yd + f * (b.range_yd - a.range_yd)
        return None

    def transonic_range(self):
        """Range at which the bullet slows to Mach 1.2, where most bullets
        start to lose their manners.  None if it stays supersonic."""
        return self._mach_crossing(1.2)

    def subsonic_range(self):
        return self._mach_crossing(1.0)

    def danger_space(self, target_height_in, at_range_yd):
        """Span of ground over which the bullet stays within a target of
        ``target_height_in`` centred at ``at_range_yd``.

        Useful for a moving or misranged target: inside this window your range
        estimate can be wrong and you still connect.
        """
        centre = self.at(at_range_yd).drop_in
        half = target_height_in / 2.0
        lo = hi = None
        for a, b in zip(self.points, self.points[1:]):
            if lo is None and a.drop_in >= centre + half > b.drop_in:
                lo = a.range_yd
            if a.drop_in >= centre - half > b.drop_in:
                hi = a.range_yd
                break
        if lo is None:
            lo = 0.0
        return lo, hi


class Solver:
    """Integrates the equations of motion and searches for launch angles."""

    def __init__(self, load, atmosphere=None, wind_speed_mph=0.0,
                 wind_angle_deg=90.0, look_angle_deg=0.0,
                 step_ft=1.0, max_time_s=15.0):
        self.load = load
        self.atmosphere = atmosphere or Atmosphere.standard()
        self.drag = DragTable(load.drag_model)
        self.wind_speed_mph = wind_speed_mph
        self.wind_angle_deg = wind_angle_deg
        self.look_angle_deg = look_angle_deg
        self.step_ft = step_ft
        self.max_time_s = max_time_s

        # Drag scale factor: every constant folded into one multiply.
        self._k = _DRAG_K * self.atmosphere.density / load.bc
        self._sound = self.atmosphere.sound_fps
        self._sg = load.stability(self.atmosphere)
        self._spin_sign = 1.0 if load.twist_right else -1.0

        look = math.radians(look_angle_deg)
        # Gravity is vertical in the real world, so in the line-of-sight frame
        # an inclined shot splits it into a component along the sight line and
        # a reduced one across it.  That reduced perpendicular component is why
        # steep shots hit high, and why this beats the old cosine "rifleman's
        # rule" of simply shortening the range.
        self._g_x = -GRAVITY * math.sin(look)
        self._g_y = -GRAVITY * math.cos(look)

        # Wind vector: the angle is the direction the wind blows *from*,
        # measured clockwise from downrange.  0 deg = headwind (12 o'clock),
        # 90 deg = from 3 o'clock, 270 deg = from 9 o'clock.
        w = wind_speed_mph * 5280.0 / 3600.0
        wa = math.radians(wind_angle_deg)
        self._wind = (-w * math.cos(wa) * math.cos(look),
                      -w * math.cos(wa) * math.sin(look),
                      -w * math.sin(wa))

    def _spin_drift_in(self, t):
        """Litz's empirical spin drift approximation, in inches.

        Positive is to the right for a right-hand twist barrel.  Returns 0
        unless the bullet's dimensions and barrel twist were supplied, since
        the gyroscopic stability factor is what drives it.
        """
        if self._sg is None or t <= 0.0:
            return 0.0
        return self._spin_sign * 1.25 * (self._sg + 1.2) * (t ** 1.83)

    # -- equations of motion -------------------------------------------------

    def _accel(self, vx, vy, vz):
        wx, wy, wz = self._wind
        rx, ry, rz = vx - wx, vy - wy, vz - wz
        speed = math.sqrt(rx * rx + ry * ry + rz * rz)
        if speed <= 0.0:
            return self._g_x, self._g_y, 0.0
        # Drag opposes the velocity *relative to the air* and scales with v^2,
        # so the vector form is -k*Cd*|v|*v; the extra |v| is `speed` here.
        f = self._k * self.drag(speed / self._sound) * speed
        return (-f * rx + self._g_x, -f * ry + self._g_y, -f * rz)

    def _integrate(self, launch_angle, max_range_yd, sample_step_yd=None):
        """RK4 march downrange.  Spin drift is *not* applied here -- it is a
        post-pass so the windage zero can be subtracted cleanly."""
        load = self.load
        max_range_ft = max_range_yd * FT_PER_YARD
        v0 = load.muzzle_velocity

        x, y, z = 0.0, -load.sight_height / INCHES_PER_FT, 0.0
        vx = v0 * math.cos(launch_angle)
        vy = v0 * math.sin(launch_angle)
        vz = 0.0
        t = 0.0

        points = []
        step_yd = sample_step_yd
        next_sample = 0.0

        def emit():
            speed = math.sqrt(vx * vx + vy * vy + vz * vz)
            points.append(TrajectoryPoint(
                range_yd=x / FT_PER_YARD,
                drop_in=y * INCHES_PER_FT,
                windage_in=z * INCHES_PER_FT,
                velocity_fps=speed,
                mach=speed / self._sound,
                time_s=t,
                energy_ftlb=load.weight_gr * speed * speed / GRAIN_FT2_TO_FTLB,
                vertical_fps=vy,
            ))

        if step_yd:
            emit()
            next_sample = step_yd

        while x < max_range_ft and t < self.max_time_s:
            speed = math.sqrt(vx * vx + vy * vy + vz * vz)
            if speed < 1.0:
                break
            dt = self.step_ft / speed

            a1 = self._accel(vx, vy, vz)
            a2 = self._accel(vx + 0.5 * dt * a1[0], vy + 0.5 * dt * a1[1],
                             vz + 0.5 * dt * a1[2])
            a3 = self._accel(vx + 0.5 * dt * a2[0], vy + 0.5 * dt * a2[1],
                             vz + 0.5 * dt * a2[2])
            a4 = self._accel(vx + dt * a3[0], vy + dt * a3[1], vz + dt * a3[2])

            ax = (a1[0] + 2.0 * a2[0] + 2.0 * a3[0] + a4[0]) / 6.0
            ay = (a1[1] + 2.0 * a2[1] + 2.0 * a3[1] + a4[1]) / 6.0
            az = (a1[2] + 2.0 * a2[2] + 2.0 * a3[2] + a4[2]) / 6.0

            x += vx * dt + 0.5 * ax * dt * dt
            y += vy * dt + 0.5 * ay * dt * dt
            z += vz * dt + 0.5 * az * dt * dt
            vx += ax * dt
            vy += ay * dt
            vz += az * dt
            t += dt

            if step_yd:
                while next_sample <= max_range_yd and x / FT_PER_YARD >= next_sample:
                    emit()
                    next_sample += step_yd
            else:
                emit()

        return points

    def _apply_windage(self, points, zero_range_yd):
        """Add spin drift, then subtract whatever windage the sight cancels.

        The rifle is zeroed in still air, so the sight is already taking out
        the spin drift present at the zero range -- but not the crosswind,
        which is why only the spin term is referenced here.
        """
        offset = 0.0
        if zero_range_yd is not None and self._sg is not None:
            for a, b in zip(points, points[1:]):
                if b.range_yd >= zero_range_yd:
                    span = b.range_yd - a.range_yd
                    f = 0.0 if span <= 0 else (zero_range_yd - a.range_yd) / span
                    offset = self._spin_drift_in(a.time_s + f * (b.time_s - a.time_s))
                    break
        for p in points:
            p.windage_in += self._spin_drift_in(p.time_s) - offset
        return points

    # -- zero solving --------------------------------------------------------

    def _drop_at(self, launch_angle, range_yd):
        """Drop (inches, relative to the line of sight) at a single range."""
        pts = self._integrate(launch_angle, range_yd + 1.0)
        if not pts:
            return -self.load.sight_height
        for a, b in zip(pts, pts[1:]):
            if b.range_yd >= range_yd:
                span = b.range_yd - a.range_yd
                f = 0.0 if span <= 0 else (range_yd - a.range_yd) / span
                return a.drop_in + f * (b.drop_in - a.drop_in)
        return pts[-1].drop_in

    def zero_angle(self, zero_range_yd, tol_in=0.002, max_iter=40):
        """Launch angle (radians above the line of sight) that puts the bullet
        on the line of sight at ``zero_range_yd``.

        Secant iteration: drop is very nearly linear in launch angle over the
        range that matters, so this converges in four or five passes.
        """
        if zero_range_yd <= 0:
            raise ValueError("zero range must be positive")

        # Seed with the flat-fire estimate and let the secant do the rest.
        a0 = math.atan2(self.load.sight_height / INCHES_PER_FT,
                        zero_range_yd * FT_PER_YARD)
        f0 = self._drop_at(a0, zero_range_yd)
        a1 = a0 + max(abs(f0), 1.0) / INCHES_PER_FT / (zero_range_yd * FT_PER_YARD)
        f1 = self._drop_at(a1, zero_range_yd)

        for _ in range(max_iter):
            if abs(f1) < tol_in:
                return a1
            denom = f1 - f0
            if abs(denom) < 1e-12:
                break
            a2 = a1 - f1 * (a1 - a0) / denom
            a2 = max(min(a2, math.radians(45.0)), math.radians(-45.0))
            a0, f0, a1, f1 = a1, f1, a2, self._drop_at(a2, zero_range_yd)

        if abs(f1) > 1.0:
            raise RuntimeError(
                "could not find a %g yd zero -- the bullet may not reach that "
                "far with this muzzle velocity and BC" % zero_range_yd)
        return a1

    def _build(self, angle, max_range_yd, zero_range_yd):
        pts = self._integrate(angle, max_range_yd,
                              sample_step_yd=Trajectory.ANALYSIS_STEP_YD)
        self._apply_windage(pts, zero_range_yd)
        return Trajectory(pts, angle, self.load, self.atmosphere,
                          zero_range_yd, self.look_angle_deg, self._sg)

    def solve(self, zero_range_yd, max_range_yd=1000.0):
        """Full solution for a rifle sighted in at ``zero_range_yd``."""
        angle = self.zero_angle(zero_range_yd)
        return self._build(angle, max_range_yd, zero_range_yd)

    def solve_from_near_zero(self, near_zero_yd, max_range_yd=1000.0,
                             tol_yd=0.02, max_iter=80):
        """Given the *near* zero you can actually shoot on a short range, find
        the far zero it implies.

        This is the backwards question, and the one that gets asked most at a
        range with only a 25 or 50 yard bay: if I am dead on at 50, where am I
        dead on again out there?  Raising the launch angle moves the near zero
        closer, so the search is monotonic and bisection is bulletproof.
        """
        if near_zero_yd <= 0:
            raise ValueError("near zero must be positive")

        def first_crossing(angle):
            pts = self._integrate(angle, max_range_yd, sample_step_yd=0.5)
            for a, b in zip(pts, pts[1:]):
                if a.drop_in < 0.0 <= b.drop_in:
                    span = b.drop_in - a.drop_in
                    f = 0.0 if span == 0 else -a.drop_in / span
                    return a.range_yd + f * (b.range_yd - a.range_yd)
            return None

        lo, hi = 0.0, math.radians(5.0)
        if first_crossing(hi) is None:
            raise RuntimeError("bullet never reaches the line of sight; check "
                               "the sight height and muzzle velocity")
        best = hi
        for _ in range(max_iter):
            mid = 0.5 * (lo + hi)
            fc = first_crossing(mid)
            if fc is None:              # too flat to ever cross -- steepen
                lo = mid
                continue
            best = mid
            if abs(fc - near_zero_yd) < tol_yd:
                break
            if fc > near_zero_yd:
                lo = mid                # crossing too far out, raise the angle
            else:
                hi = mid

        traj = self._build(best, max_range_yd, None)
        traj.zero_range_yd = traj.far_zero() or near_zero_yd
        self._apply_windage(traj.points, traj.zero_range_yd)
        traj._zeros = None
        return traj

    def point_blank_range(self, vital_zone_in, max_range_yd=1000.0,
                          tol_in=0.005, max_iter=60):
        """Maximum point blank range for a target ``vital_zone_in`` tall.

        Hold dead centre and the bullet never rises or falls more than half the
        vital zone from the muzzle out to ``max_pbr``.  This is the sight-in
        that hunters actually want: one hold, no dialling, no guessing.

        Returns ``(near_zero, far_zero, max_pbr)`` -- sight in at ``far_zero``.
        """
        if vital_zone_in <= 0:
            raise ValueError("vital zone must be positive")
        half = vital_zone_in / 2.0

        lo, hi = 0.0, math.radians(3.0)
        angle = hi
        for _ in range(max_iter):
            angle = 0.5 * (lo + hi)
            pts = self._integrate(angle, max_range_yd, sample_step_yd=1.0)
            apex = max((p.drop_in for p in pts), default=-1e9)
            if abs(apex - half) < tol_in:
                break
            if apex < half:
                lo = angle
            else:
                hi = angle

        traj = self._build(angle, max_range_yd, None)
        zs = traj.zeros()
        near = zs[0] if zs else None
        far = zs[-1] if len(zs) > 1 else None
        traj.zero_range_yd = far

        max_pbr = None
        for a, b in zip(traj.points, traj.points[1:]):
            if a.drop_in >= -half > b.drop_in:
                span = b.drop_in - a.drop_in
                f = 0.0 if span == 0 else (-half - a.drop_in) / span
                max_pbr = a.range_yd + f * (b.range_yd - a.range_yd)
                break
        return near, far, max_pbr, traj
