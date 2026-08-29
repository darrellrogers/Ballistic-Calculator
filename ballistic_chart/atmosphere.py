"""Air density and speed of sound.

Everything the solver needs from the weather reduces to two numbers: the air
density ratio (relative to the ICAO sea-level standard the BC was measured in)
and the local speed of sound.

The one input people get wrong is pressure.  A weather app, an airport METAR,
or a car barometer reports *sea-level corrected* pressure (altimeter setting) --
the altitude correction has already been baked in, so you must also give the
altitude.  A Kestrel or any handheld weather meter reports *station* pressure,
which is the real pressure where you are standing; pass that with
``pressure_is_station=True`` and the altitude is ignored.  Mixing these up on a
mountain is worth several feet of drop at 1000 yards.
"""

import math

# ICAO standard sea level, which is the reference G1/G7 BCs are stated against.
STD_DENSITY = 0.0764742      # lb/ft^3
STD_TEMP_F = 59.0
STD_PRESSURE_INHG = 29.92126
STD_SOUND_FPS = 1116.45

_R_DRY = 53.3524             # ft*lbf/(lb*degR), dry air
_R_VAPOR = 85.7797           # ft*lbf/(lb*degR), water vapour
_INHG_TO_PSF = 70.7262
_MBAR_PER_INHG = 33.8639


def fahrenheit_to_rankine(t_f):
    return t_f + 459.67


def saturation_vapor_pressure_inhg(t_f):
    """Buck equation over water, returned in inches of mercury."""
    t_c = (t_f - 32.0) / 1.8
    mbar = 6.1121 * math.exp((18.678 - t_c / 234.5) * (t_c / (257.14 + t_c)))
    return mbar / _MBAR_PER_INHG


def station_pressure_inhg(sea_level_inhg, altitude_ft):
    """Undo the sea-level correction to recover true pressure at altitude."""
    if altitude_ft <= 0:
        return sea_level_inhg
    return sea_level_inhg * (1.0 - 6.8755856e-6 * altitude_ft) ** 5.2558797


class Atmosphere:
    """Air state at the firing point."""

    __slots__ = ("temp_f", "pressure_inhg", "humidity", "altitude_ft",
                 "density", "density_ratio", "sound_fps")

    def __init__(self, temp_f=STD_TEMP_F, pressure_inhg=STD_PRESSURE_INHG,
                 humidity=0.0, altitude_ft=0.0, pressure_is_station=False):
        if not -100.0 <= temp_f <= 160.0:
            raise ValueError("temperature %r F is outside a believable range" % temp_f)
        if not 0.0 <= humidity <= 1.0:
            raise ValueError("humidity must be a fraction 0..1, got %r" % humidity)

        self.temp_f = temp_f
        self.humidity = humidity
        self.altitude_ft = altitude_ft
        self.pressure_inhg = (pressure_inhg if pressure_is_station
                              else station_pressure_inhg(pressure_inhg, altitude_ft))

        t_r = fahrenheit_to_rankine(temp_f)
        p_vapor = min(humidity * saturation_vapor_pressure_inhg(temp_f),
                      self.pressure_inhg)
        p_dry = self.pressure_inhg - p_vapor

        # Humid air is *less* dense than dry air: water vapour is lighter than
        # the N2/O2 it displaces, hence the two-term partial-pressure sum.
        self.density = (p_dry * _INHG_TO_PSF / (_R_DRY * t_r)
                        + p_vapor * _INHG_TO_PSF / (_R_VAPOR * t_r))
        self.density_ratio = self.density / STD_DENSITY
        self.sound_fps = 49.0223 * math.sqrt(t_r)

    @classmethod
    def standard(cls):
        return cls()

    def __repr__(self):
        return ("Atmosphere(%.0fF, %.2f inHg station, %.0f%% RH, %.0f ft "
                "-> density ratio %.4f, mach 1 = %.0f fps)"
                % (self.temp_f, self.pressure_inhg, self.humidity * 100.0,
                   self.altitude_ft, self.density_ratio, self.sound_fps))
