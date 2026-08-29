"""Starter library of common factory loads and sight heights.

These are advertised/nominal numbers, and advertised numbers are optimistic.
Muzzle velocity in particular is quoted from a test barrel that is not your
barrel: a 16" AR runs 150-250 fps slower than the 20" the box was written for,
and a chronograph is the only way to know.  Treat every entry here as a
starting point to be trued against what your rifle actually does on paper.

Where a G7 BC is published for a boat-tail bullet it is used in preference to
G1 -- G7 is a much better shape match and holds up far better past 600 yards.

``bullet_length_in`` is only filled in where a reliable figure was available;
it is needed for the gyroscopic stability and spin drift estimate, and those
are simply omitted when it is missing rather than guessed at.
"""

from collections import OrderedDict

from .solver import Load

# Typical distance from bore centreline to the centre of the sight.
SIGHT_HEIGHTS = OrderedDict((
    ("Bolt rifle, scope", 1.5),
    ("Bolt rifle, high rings", 1.8),
    ("AR-15 / AR-10, optic", 2.6),
    ("AR-15, iron sights", 2.5),
    ("Lever / iron sights", 0.8),
    ("Handgun", 0.6),
))

# name -> dict of Load kwargs.  caliber_in/bullet_length_in/twist_in are
# optional and only drive the stability and spin drift estimate.
_LOADS = (
    # -- rimfire ---------------------------------------------------------
    dict(name=".22 LR 40gr standard velocity", bc=0.125, drag_model="G1",
         muzzle_velocity=1080, weight_gr=40, caliber_in=0.224,
         bullet_length_in=0.470, twist_in=16.0, sight_height=1.5),
    dict(name=".22 LR 40gr high velocity", bc=0.138, drag_model="G1",
         muzzle_velocity=1255, weight_gr=40, caliber_in=0.224,
         bullet_length_in=0.470, twist_in=16.0, sight_height=1.5),
    # Dimensions deliberately omitted: Miller's twist rule badly under-reads
    # stability at this length-to-caliber ratio and would flag a cartridge that
    # shoots perfectly well from its standard 1:9 barrel as unstable.
    dict(name=".17 HMR 17gr V-Max", bc=0.125, drag_model="G1",
         muzzle_velocity=2550, weight_gr=17, sight_height=1.5),

    # -- handgun ---------------------------------------------------------
    dict(name="9mm 115gr FMJ", bc=0.140, drag_model="G1",
         muzzle_velocity=1180, weight_gr=115, sight_height=0.6),
    dict(name="9mm 124gr FMJ", bc=0.150, drag_model="G1",
         muzzle_velocity=1150, weight_gr=124, sight_height=0.6),
    dict(name=".40 S&W 180gr FMJ", bc=0.164, drag_model="G1",
         muzzle_velocity=1000, weight_gr=180, sight_height=0.6),
    dict(name=".45 ACP 230gr FMJ", bc=0.195, drag_model="G1",
         muzzle_velocity=850, weight_gr=230, sight_height=0.6),
    dict(name=".357 Mag 158gr JHP", bc=0.206, drag_model="G1",
         muzzle_velocity=1240, weight_gr=158, sight_height=0.6),
    dict(name=".44 Mag 240gr JHP", bc=0.205, drag_model="G1",
         muzzle_velocity=1350, weight_gr=240, sight_height=0.6),

    # -- .22 centrefire --------------------------------------------------
    dict(name="5.56 55gr M193", bc=0.243, drag_model="G1",
         muzzle_velocity=3240, weight_gr=55, caliber_in=0.224,
         bullet_length_in=0.760, twist_in=7.0, sight_height=2.6),
    dict(name="5.56 62gr M855", bc=0.304, drag_model="G1",
         muzzle_velocity=3020, weight_gr=62, caliber_in=0.224,
         bullet_length_in=0.906, twist_in=7.0, sight_height=2.6),
    dict(name=".223 Rem 69gr SMK", bc=0.185, drag_model="G7",
         muzzle_velocity=2950, weight_gr=69, caliber_in=0.224,
         bullet_length_in=0.900, twist_in=8.0, sight_height=2.6),
    dict(name=".223 Rem 77gr SMK", bc=0.191, drag_model="G7",
         muzzle_velocity=2750, weight_gr=77, caliber_in=0.224,
         bullet_length_in=0.990, twist_in=7.0, sight_height=2.6),

    # -- 6 / 6.5 mm ------------------------------------------------------
    dict(name=".243 Win 95gr SST", bc=0.355, drag_model="G1",
         muzzle_velocity=2950, weight_gr=95, caliber_in=0.243,
         bullet_length_in=1.100, twist_in=9.25, sight_height=1.5),
    dict(name="6mm Creedmoor 108gr ELD-M", bc=0.270, drag_model="G7",
         muzzle_velocity=2960, weight_gr=108, caliber_in=0.243,
         bullet_length_in=1.185, twist_in=7.5, sight_height=1.5),
    dict(name="6.5 Creedmoor 140gr ELD-M", bc=0.315, drag_model="G7",
         muzzle_velocity=2710, weight_gr=140, caliber_in=0.264,
         bullet_length_in=1.335, twist_in=8.0, sight_height=1.5),
    dict(name="6.5 Creedmoor 147gr ELD-M", bc=0.351, drag_model="G7",
         muzzle_velocity=2695, weight_gr=147, caliber_in=0.264,
         bullet_length_in=1.470, twist_in=8.0, sight_height=1.5),
    dict(name="6.5 Grendel 123gr SST", bc=0.255, drag_model="G7",
         muzzle_velocity=2580, weight_gr=123, caliber_in=0.264,
         bullet_length_in=1.230, twist_in=8.0, sight_height=2.6),

    # -- .270 / 7mm ------------------------------------------------------
    dict(name=".270 Win 130gr SST", bc=0.460, drag_model="G1",
         muzzle_velocity=3060, weight_gr=130, caliber_in=0.277,
         bullet_length_in=1.240, twist_in=10.0, sight_height=1.5),
    dict(name="7mm-08 140gr", bc=0.485, drag_model="G1",
         muzzle_velocity=2800, weight_gr=140, caliber_in=0.284,
         bullet_length_in=1.250, twist_in=9.5, sight_height=1.5),
    dict(name="7mm Rem Mag 162gr ELD-X", bc=0.315, drag_model="G7",
         muzzle_velocity=2940, weight_gr=162, caliber_in=0.284,
         bullet_length_in=1.435, twist_in=9.0, sight_height=1.5),

    # -- .30 cal ---------------------------------------------------------
    dict(name=".300 BLK 125gr supersonic", bc=0.340, drag_model="G1",
         muzzle_velocity=2175, weight_gr=125, caliber_in=0.308,
         bullet_length_in=1.070, twist_in=8.0, sight_height=2.6),
    dict(name=".300 BLK 220gr subsonic", bc=0.608, drag_model="G1",
         muzzle_velocity=1010, weight_gr=220, caliber_in=0.308,
         bullet_length_in=1.510, twist_in=8.0, sight_height=2.6),
    dict(name="7.62x39 123gr FMJ", bc=0.295, drag_model="G1",
         muzzle_velocity=2350, weight_gr=123, caliber_in=0.311,
         bullet_length_in=1.020, twist_in=9.45, sight_height=1.5),
    dict(name=".30-30 Win 150gr FN", bc=0.218, drag_model="G1",
         muzzle_velocity=2390, weight_gr=150, sight_height=0.8),
    dict(name=".308 Win 150gr SP", bc=0.387, drag_model="G1",
         muzzle_velocity=2820, weight_gr=150, caliber_in=0.308,
         bullet_length_in=1.100, twist_in=10.0, sight_height=1.5),
    dict(name=".308 Win 168gr Federal GMM", bc=0.462, drag_model="G1",
         muzzle_velocity=2650, weight_gr=168, caliber_in=0.308,
         bullet_length_in=1.215, twist_in=10.0, sight_height=1.5),
    dict(name=".308 Win 175gr SMK", bc=0.243, drag_model="G7",
         muzzle_velocity=2600, weight_gr=175, caliber_in=0.308,
         bullet_length_in=1.240, twist_in=10.0, sight_height=1.5),
    dict(name=".30-06 165gr SST", bc=0.447, drag_model="G1",
         muzzle_velocity=2800, weight_gr=165, caliber_in=0.308,
         bullet_length_in=1.180, twist_in=10.0, sight_height=1.5),
    dict(name=".300 Win Mag 190gr SMK", bc=0.283, drag_model="G7",
         muzzle_velocity=2900, weight_gr=190, caliber_in=0.308,
         bullet_length_in=1.400, twist_in=10.0, sight_height=1.5),
    dict(name=".300 Win Mag 212gr ELD-X", bc=0.336, drag_model="G7",
         muzzle_velocity=2790, weight_gr=212, caliber_in=0.308,
         bullet_length_in=1.520, twist_in=10.0, sight_height=1.5),

    # -- big bore --------------------------------------------------------
    dict(name=".338 Lapua 285gr ELD-M", bc=0.381, drag_model="G7",
         muzzle_velocity=2745, weight_gr=285, caliber_in=0.338,
         bullet_length_in=1.740, twist_in=9.35, sight_height=1.8),
    dict(name=".45-70 405gr", bc=0.281, drag_model="G1",
         muzzle_velocity=1330, weight_gr=405, sight_height=0.8),
    dict(name=".50 BMG 750gr A-Max", bc=0.381, drag_model="G7",
         muzzle_velocity=2820, weight_gr=750, caliber_in=0.510,
         bullet_length_in=2.290, twist_in=15.0, sight_height=2.5),
)

PRESETS = OrderedDict((d["name"], d) for d in _LOADS)


def load_names():
    return list(PRESETS)


def build(name, **overrides):
    """Return a :class:`Load` from a preset, with any field overridden."""
    if name not in PRESETS:
        raise KeyError("no preset named %r" % name)
    kwargs = dict(PRESETS[name])
    kwargs.update(overrides)
    return Load(**kwargs)
