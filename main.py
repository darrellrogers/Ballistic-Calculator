"""Darrell's Ballistic Calculator -- a ballistics calculator for the firing line.

Kivy front end.  The same engine runs on the desktop through
``python3 -m ballistic_calculator.cli``; this module is only presentation, so if a number
looks wrong the place to argue with it is ``ballistic_calculator/solver.py``.

UI decisions here are all driven by the fact that this gets used outdoors,
one-handed, in the sun, possibly with hearing protection on and definitely
without a keyboard:

  * the two zeros are the headline and are set in the largest type on screen
  * every numeric field has +/- steppers so nothing needs typing at the bench
  * the load, the sight height and the conditions are saved between sessions,
    because nobody wants to re-enter their rifle every trip
  * no network calls anywhere -- ranges are usually where signal is not
"""

import json
import os
import traceback

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import (BooleanProperty, ListProperty, NumericProperty,
                             ObjectProperty, StringProperty)
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.screenmanager import ScreenManager, Screen, SlideTransition

from ballistic_calculator.atmosphere import Atmosphere
from ballistic_calculator.presets import PRESETS, SIGHT_HEIGHTS, build, load_names
from ballistic_calculator.solver import Load, Solver

__version__ = "1.0"

BG = (0.07, 0.08, 0.10, 1)
CARD = (0.13, 0.14, 0.17, 1)
FIELD = (0.19, 0.20, 0.24, 1)
ACCENT = (1.00, 0.64, 0.11, 1)
TEXT = (0.94, 0.94, 0.95, 1)
MUTED = (0.60, 0.62, 0.67, 1)
GOOD = (0.35, 0.82, 0.48, 1)
BAD = (0.95, 0.36, 0.32, 1)

# Index is the clock hour the wind blows FROM; index * 30 gives the bearing
# the solver wants, measured clockwise from downrange.
WIND_CLOCK = ["12 o'clock (head)", "1 o'clock", "2 o'clock",
              "3 o'clock (right)", "4 o'clock", "5 o'clock",
              "6 o'clock (tail)", "7 o'clock", "8 o'clock",
              "9 o'clock (left)", "10 o'clock", "11 o'clock"]


KV = """
#:import dp kivy.metrics.dp

<Card@BoxLayout>:
    orientation: "vertical"
    padding: dp(12)
    spacing: dp(8)
    size_hint_y: None
    height: self.minimum_height
    canvas.before:
        Color:
            rgba: app.CARD
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(10)]

<SectionLabel@Label>:
    size_hint_y: None
    height: dp(24)
    halign: "left"
    valign: "middle"
    text_size: self.width, None
    font_size: dp(13)
    bold: True
    color: app.ACCENT

<Hint@Label>:
    size_hint_y: None
    height: self.texture_size[1]
    halign: "left"
    valign: "top"
    text_size: self.width, None
    font_size: dp(12)
    color: app.MUTED

<NavButton@ToggleButton>:
    group: "nav"
    allow_no_selection: False
    background_normal: ""
    background_down: ""
    background_color: app.CARD if self.state == "normal" else app.FIELD
    color: app.MUTED if self.state == "normal" else app.ACCENT
    font_size: dp(14)
    bold: True

<BigButton@Button>:
    size_hint_y: None
    height: dp(54)
    background_normal: ""
    background_down: ""
    background_color: app.ACCENT
    color: 0.05, 0.05, 0.06, 1
    font_size: dp(18)
    bold: True

<ModeButton@ToggleButton>:
    group: "mode"
    allow_no_selection: False
    size_hint_y: None
    height: dp(44)
    background_normal: ""
    background_down: ""
    background_color: app.FIELD if self.state == "normal" else app.ACCENT
    color: app.TEXT if self.state == "normal" else (0.05, 0.05, 0.06, 1)
    font_size: dp(13)
    bold: True

<NumberField>:
    orientation: "horizontal"
    size_hint_y: None
    height: dp(44)
    spacing: dp(6)
    Label:
        text: root.label
        size_hint_x: 0.40
        halign: "left"
        valign: "middle"
        text_size: self.width, None
        font_size: dp(14)
        color: app.TEXT
    Button:
        text: "-"
        size_hint_x: None
        width: dp(44)
        font_size: dp(22)
        background_normal: ""
        background_down: ""
        background_color: app.FIELD
        color: app.ACCENT
        on_release: root.bump(-1)
        on_press: root.hold(-1)
    TextInput:
        id: entry
        text: root.value
        multiline: False
        halign: "center"
        input_type: "number"
        font_size: dp(17)
        padding: [dp(4), dp(10)]
        background_color: app.FIELD
        foreground_color: app.TEXT
        cursor_color: app.ACCENT
        on_text: root.value = self.text
    Button:
        text: "+"
        size_hint_x: None
        width: dp(44)
        font_size: dp(22)
        background_normal: ""
        background_down: ""
        background_color: app.FIELD
        color: app.ACCENT
        on_release: root.bump(1)
    Label:
        text: root.unit
        size_hint_x: None
        width: dp(34)
        halign: "left"
        valign: "middle"
        text_size: self.width, None
        font_size: dp(12)
        color: app.MUTED

<PickField>:
    orientation: "horizontal"
    size_hint_y: None
    height: dp(44)
    spacing: dp(6)
    Label:
        text: root.label
        size_hint_x: 0.40
        halign: "left"
        valign: "middle"
        text_size: self.width, None
        font_size: dp(14)
        color: app.TEXT
    Spinner:
        id: spin
        text: root.value
        values: root.options
        font_size: dp(14)
        background_normal: ""
        background_down: ""
        background_color: app.FIELD
        color: app.TEXT
        on_text: root.value = self.text

<StatRow>:
    orientation: "horizontal"
    size_hint_y: None
    height: dp(30)
    Label:
        text: root.label
        halign: "left"
        valign: "middle"
        text_size: self.width, None
        font_size: dp(14)
        color: app.MUTED
    Label:
        text: root.value
        halign: "right"
        valign: "middle"
        text_size: self.width, None
        font_size: dp(15)
        bold: True
        color: root.tint
"""


class NumberField(BoxLayout):
    label = StringProperty("")
    value = StringProperty("0")
    unit = StringProperty("")
    step = NumericProperty(1.0)
    minimum = NumericProperty(-1e9)
    maximum = NumericProperty(1e9)
    decimals = NumericProperty(0)

    def number(self, default=0.0):
        try:
            return float(str(self.value).strip())
        except (TypeError, ValueError):
            return default

    def bump(self, direction):
        v = self.number() + direction * self.step
        v = max(self.minimum, min(self.maximum, v))
        self.value = ("%%.%df" % int(self.decimals)) % v

    def hold(self, direction):
        pass


class PickField(BoxLayout):
    label = StringProperty("")
    value = StringProperty("")
    options = ListProperty([])


class StatRow(BoxLayout):
    label = StringProperty("")
    value = StringProperty("")
    tint = ListProperty(list(TEXT))


class SetupScreen(Screen):
    """Everything you tell the app.  Grouped so the things that change every
    trip (conditions) are separate from the things that almost never change
    (the rifle)."""

    def build_ui(self, app):
        from kivy.uix.scrollview import ScrollView
        from kivy.factory import Factory

        root = BoxLayout(orientation="vertical")
        scroll = ScrollView(do_scroll_x=False)
        body = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(10),
                         size_hint_y=None)
        body.bind(minimum_height=body.setter("height"))

        def card(title):
            c = Factory.Card()
            lbl = Factory.SectionLabel(text=title)
            c.add_widget(lbl)
            body.add_widget(c)
            return c

        f = app.fields

        # -- the rifle and its ammunition ---------------------------------
        c = card("LOAD")
        f["preset"] = PickField(label="Preset",
                                options=["Custom"] + load_names(),
                                value=app.state.get("preset", ".308 Win 168gr Federal GMM"))
        f["preset"].bind(value=app.on_preset)
        c.add_widget(f["preset"])
        f["drag"] = PickField(label="Drag model", options=["G1", "G7"],
                              value=app.state.get("drag", "G1"))
        c.add_widget(f["drag"])
        f["bc"] = NumberField(label="BC", unit="",
                              step=0.001, decimals=3,
                              minimum=0.001, maximum=2.0,
                              value=app.state.get("bc", "0.462"))
        c.add_widget(f["bc"])
        f["mv"] = NumberField(label="Muzzle vel", unit="fps", step=10,
                              minimum=100, maximum=5000,
                              value=app.state.get("mv", "2650"))
        c.add_widget(f["mv"])
        f["weight"] = NumberField(label="Bullet wt", unit="gr", step=1,
                                  minimum=1, maximum=1000,
                                  value=app.state.get("weight", "168"))
        c.add_widget(f["weight"])
        c.add_widget(Factory.Hint(
            text="BC is the ballistic coefficient off the box. Box velocity comes "
                 "from a test barrel, not yours: a short one can be 200 fps "
                 "slower. Chronograph it if you can."))

        # -- sight -------------------------------------------------------
        c = card("SIGHT HEIGHT")
        f["mount"] = PickField(label="Mount", options=list(SIGHT_HEIGHTS),
                               value=app.state.get("mount", "Bolt rifle, scope"))
        f["mount"].bind(value=app.on_mount)
        c.add_widget(f["mount"])
        f["sight"] = NumberField(label="Height", unit="in",
                                 step=0.1, decimals=2, minimum=0.1, maximum=6.0,
                                 value=app.state.get("sight", "1.50"))
        c.add_widget(f["sight"])
        c.add_widget(Factory.Hint(
            text="Measure from the centre of the bore to the centre of the "
                 "scope tube. This one number moves the near zero more than "
                 "anything else."))

        # -- what to solve for -------------------------------------------
        c = card("SOLVE FOR")
        modes = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        app.mode_buttons = {}
        for key, text in (("zero", "Zero range"),
                          ("near", "Near zero"),
                          ("pbr", "Point blank")):
            b = Factory.ModeButton(text=text)
            b.mode_key = key
            b.bind(on_release=app.on_mode)
            modes.add_widget(b)
            app.mode_buttons[key] = b
        c.add_widget(modes)
        f["target"] = NumberField(label="Zero range", unit="yd", step=5,
                                  minimum=1, maximum=2000,
                                  value=app.state.get("target", "200"))
        c.add_widget(f["target"])
        app.mode_hint = Factory.Hint(text="")
        c.add_widget(app.mode_hint)

        # -- conditions ---------------------------------------------------
        c = card("CONDITIONS")
        f["temp"] = NumberField(label="Temp", unit="F", step=5,
                                minimum=-60, maximum=140,
                                value=app.state.get("temp", "59"))
        c.add_widget(f["temp"])
        f["ptype"] = PickField(label="Pressure is",
                               options=["Sea-level (weather app)",
                                        "Station (Kestrel)"],
                               value=app.state.get("ptype", "Sea-level (weather app)"))
        c.add_widget(f["ptype"])
        f["pressure"] = NumberField(label="Pressure", unit="inHg", step=0.1,
                                    decimals=2, minimum=15, maximum=32,
                                    value=app.state.get("pressure", "29.92"))
        c.add_widget(f["pressure"])
        f["altitude"] = NumberField(label="Altitude", unit="ft", step=250,
                                    minimum=-1000, maximum=20000,
                                    value=app.state.get("altitude", "0"))
        c.add_widget(f["altitude"])
        f["humidity"] = NumberField(label="Humidity", unit="%", step=5,
                                    minimum=0, maximum=100,
                                    value=app.state.get("humidity", "50"))
        c.add_widget(f["humidity"])
        f["wind"] = NumberField(label="Wind", unit="mph", step=1,
                                minimum=0, maximum=60,
                                value=app.state.get("wind", "0"))
        c.add_widget(f["wind"])
        f["windclock"] = PickField(label="Wind from", options=WIND_CLOCK,
                                   value=app.state.get("windclock", "3 o'clock (right)"))
        c.add_widget(f["windclock"])
        f["look"] = NumberField(label="Incline", unit="deg", step=5,
                                minimum=-60, maximum=60,
                                value=app.state.get("look", "0"))
        c.add_widget(f["look"])
        c.add_widget(Factory.Hint(
            text="Altitude only matters when the pressure is a sea-level "
                 "figure. A Kestrel already measures where you stand, so pick "
                 "Station and the altitude is ignored."))

        # -- output -------------------------------------------------------
        c = card("RANGE CARD")
        f["maxrange"] = NumberField(label="Out to", unit="yd", step=50,
                                    minimum=25, maximum=2000,
                                    value=app.state.get("maxrange", "600"))
        c.add_widget(f["maxrange"])
        f["step"] = NumberField(label="Every", unit="yd", step=25,
                                minimum=5, maximum=200,
                                value=app.state.get("step", "50"))
        c.add_widget(f["step"])

        calc = Factory.BigButton(text="CALCULATE")
        calc.bind(on_release=app.calculate)
        body.add_widget(calc)
        body.add_widget(Label(size_hint_y=None, height=dp(8)))

        scroll.add_widget(body)
        root.add_widget(scroll)
        self.add_widget(root)


class ResultScreen(Screen):
    """The answer, with the two zeros set large enough to read at arm's
    length in the sun."""

    def build_ui(self, app):
        from kivy.uix.scrollview import ScrollView
        from kivy.factory import Factory

        scroll = ScrollView(do_scroll_x=False)
        body = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(10),
                         size_hint_y=None)
        body.bind(minimum_height=body.setter("height"))

        app.result_title = Label(
            text="", size_hint_y=None, height=dp(22), font_size=dp(14),
            color=MUTED, halign="center", valign="middle")
        app.result_title.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
        body.add_widget(app.result_title)

        zeros = Factory.Card()
        row = BoxLayout(size_hint_y=None, height=dp(110), spacing=dp(10))
        app.near_box = self._zero_box("NEAR ZERO")
        app.far_box = self._zero_box("FAR ZERO")
        row.add_widget(app.near_box[0])
        row.add_widget(app.far_box[0])
        zeros.add_widget(row)
        body.add_widget(zeros)

        app.stats_card = Factory.Card()
        app.stats_card.add_widget(Factory.SectionLabel(text="TRAJECTORY"))
        body.add_widget(app.stats_card)

        app.notes_card = Factory.Card()
        app.notes_card.add_widget(Factory.SectionLabel(text="NOTES"))
        app.notes_label = Factory.Hint(text="")
        app.notes_card.add_widget(app.notes_label)
        body.add_widget(app.notes_card)

        scroll.add_widget(body)
        self.add_widget(scroll)

    @staticmethod
    def _zero_box(caption):
        box = BoxLayout(orientation="vertical")
        cap = Label(text=caption, size_hint_y=None, height=dp(20),
                    font_size=dp(12), bold=True, color=MUTED)
        val = Label(text="--", font_size=dp(46), bold=True, color=ACCENT)
        unit = Label(text="yards", size_hint_y=None, height=dp(18),
                     font_size=dp(12), color=MUTED)
        box.add_widget(cap)
        box.add_widget(val)
        box.add_widget(unit)
        return box, val, unit


class TableScreen(Screen):
    """The range card.  Drop is what you hold or dial, relative to the
    crosshair."""

    def build_ui(self, app):
        from kivy.uix.scrollview import ScrollView

        root = BoxLayout(orientation="vertical", padding=dp(6), spacing=dp(4))
        header = GridLayout(cols=6, size_hint_y=None, height=dp(28))
        for txt in ("YD", "DROP", "MOA", "MIL", "WIND", "FPS"):
            header.add_widget(Label(text=txt, font_size=dp(12), bold=True,
                                    color=ACCENT))
        root.add_widget(header)

        scroll = ScrollView(do_scroll_x=False)
        app.table_grid = GridLayout(cols=6, size_hint_y=None, spacing=dp(1))
        app.table_grid.bind(minimum_height=app.table_grid.setter("height"))
        scroll.add_widget(app.table_grid)
        root.add_widget(scroll)
        self.add_widget(root)


MODE_HINTS = {
    "zero": "You know what you sighted in at. This gives you the second "
            "crossing and the whole curve.",
    "near": "You only have a short bay. Enter the distance you are dead on "
            "at now, and this finds the far zero it gives you.",
    "pbr": "Enter the vital zone height. This picks the sight-in distance "
           "that lets you hold dead centre as far out as possible.",
}

# mode -> (field label, unit, step, decimals, default).  Labels are kept short
# so they fit the label column on a narrow phone without wrapping.
MODE_LABELS = {
    "zero": ("Zero at", "yd", 5, 0, 200.0),
    "near": ("Dead on at", "yd", 5, 0, 50.0),
    "pbr": ("Vitals", "in", 1, 0, 6.0),
}


class BallisticCalculatorApp(App):
    """Darrell's Ballistic Calculator."""

    title = "Darrell's Ballistic Calculator"

    CARD = ListProperty(list(CARD))
    FIELD = ListProperty(list(FIELD))
    ACCENT = ListProperty(list(ACCENT))
    TEXT = ListProperty(list(TEXT))
    MUTED = ListProperty(list(MUTED))

    def __init__(self, **kw):
        super().__init__(**kw)
        self.fields = {}
        self.state = {}
        self.mode = "zero"
        self.trajectory = None
        self.mode_buttons = {}

    # -- persistence ------------------------------------------------------

    @property
    def state_path(self):
        return os.path.join(self.user_data_dir, "profile.json")

    def load_state(self):
        try:
            with open(self.state_path) as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                self.state = {k: str(v) for k, v in data.items()}
        except (OSError, ValueError):
            self.state = {}

    def save_state(self):
        data = {k: fld.value for k, fld in self.fields.items()}
        data["mode"] = self.mode
        try:
            os.makedirs(self.user_data_dir, exist_ok=True)
            with open(self.state_path, "w") as fh:
                json.dump(data, fh)
        except OSError:
            pass                    # a read-only home is not worth crashing over

    def on_stop(self):
        self.save_state()

    def on_pause(self):
        self.save_state()
        return True

    # -- construction -----------------------------------------------------

    def build(self):
        Builder.load_string(KV)
        Window.clearcolor = BG
        self.load_state()

        root = BoxLayout(orientation="vertical")

        bar = BoxLayout(size_hint_y=None, height=dp(46), padding=[dp(10), 0])
        title = Label(text="[b]DARRELL'S[/b] BALLISTIC CALCULATOR", markup=True,
                      font_size=dp(16), color=ACCENT, halign="left",
                      valign="middle")
        title.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
        bar.add_widget(title)
        root.add_widget(bar)

        self.sm = ScreenManager(transition=SlideTransition(duration=0.15))
        self.setup_screen = SetupScreen(name="setup")
        self.result_screen = ResultScreen(name="result")
        self.table_screen = TableScreen(name="table")
        for scr in (self.setup_screen, self.result_screen, self.table_screen):
            scr.build_ui(self)
            self.sm.add_widget(scr)
        root.add_widget(self.sm)

        from kivy.factory import Factory
        nav = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(2))
        self.nav_buttons = {}
        for key, text in (("setup", "SETUP"), ("result", "ZEROS"),
                          ("table", "RANGE CARD")):
            b = Factory.NavButton(text=text)
            b.screen_key = key
            b.bind(on_release=self.on_nav)
            nav.add_widget(b)
            self.nav_buttons[key] = b
        self.nav_buttons["setup"].state = "down"
        root.add_widget(nav)

        self.set_mode(self.state.get("mode", "zero"), recalc=False)
        Clock.schedule_once(lambda dt: self.calculate(None), 0.3)
        return root

    # -- interaction ------------------------------------------------------

    def on_nav(self, button):
        self.sm.current = button.screen_key

    def on_mode(self, button):
        self.set_mode(button.mode_key)

    def set_mode(self, mode, recalc=True):
        if mode not in MODE_HINTS:
            mode = "zero"
        self.mode = mode
        for key, btn in self.mode_buttons.items():
            btn.state = "down" if key == mode else "normal"
        label, unit, step, decimals, default = MODE_LABELS[mode]
        fld = self.fields["target"]
        fld.label, fld.unit = label, unit
        fld.step, fld.decimals = step, decimals
        fld.maximum = 2000 if mode != "pbr" else 60
        saved = self.state.get("target_%s" % mode)
        fld.value = saved if saved else ("%%.%df" % decimals) % default
        self.mode_hint.text = MODE_HINTS[mode]
        if recalc:
            self.calculate(None)

    def on_preset(self, field, name):
        """Fill the load fields in from the library."""
        if name == "Custom" or name not in PRESETS:
            return
        d = PRESETS[name]
        self.fields["bc"].value = "%.3f" % d["bc"]
        self.fields["drag"].value = d["drag_model"]
        self.fields["mv"].value = "%.0f" % d["muzzle_velocity"]
        self.fields["weight"].value = "%.0f" % d["weight_gr"]
        self.fields["sight"].value = "%.2f" % d.get("sight_height", 1.5)

    def on_mount(self, field, name):
        if name in SIGHT_HEIGHTS:
            self.fields["sight"].value = "%.2f" % SIGHT_HEIGHTS[name]

    # -- the actual work --------------------------------------------------

    def _build_load(self):
        f = self.fields
        preset = f["preset"].value
        extra = {}
        if preset in PRESETS:
            for key in ("caliber_in", "bullet_length_in", "twist_in"):
                if PRESETS[preset].get(key):
                    extra[key] = PRESETS[preset][key]
        return Load(
            name=preset if preset != "Custom" else "Custom load",
            bc=f["bc"].number(0.5),
            muzzle_velocity=f["mv"].number(2700),
            weight_gr=f["weight"].number(150),
            drag_model=f["drag"].value or "G1",
            sight_height=f["sight"].number(1.5),
            **extra)

    def _build_solver(self, load):
        f = self.fields
        atm = Atmosphere(
            temp_f=f["temp"].number(59),
            pressure_inhg=f["pressure"].number(29.92),
            humidity=max(0.0, min(100.0, f["humidity"].number(50))) / 100.0,
            altitude_ft=f["altitude"].number(0),
            pressure_is_station=f["ptype"].value.startswith("Station"))
        try:
            hour = WIND_CLOCK.index(f["windclock"].value)
        except ValueError:
            hour = 3
        return Solver(load, atm,
                      wind_speed_mph=f["wind"].number(0),
                      wind_angle_deg=hour * 30.0,
                      look_angle_deg=f["look"].number(0))

    def calculate(self, _button):
        try:
            load = self._build_load()
            solver = self._build_solver(load)
            max_range = max(25.0, self.fields["maxrange"].number(600))
            target = self.fields["target"].number(200)
            if self.mode != "pbr":
                # Always integrate past the zero itself, otherwise a zero set
                # beyond the card length leaves the apex and far zero off the
                # end of the solution.
                max_range = max(max_range, target * 1.15)

            if self.mode == "pbr":
                near, far, pbr, traj = solver.point_blank_range(target, max_range)
                extra = ("Sight in at %s and hold dead centre from the muzzle "
                         "out to %s." % (_yd(far), _yd(pbr)))
            elif self.mode == "near":
                traj = solver.solve_from_near_zero(target, max_range)
                extra = ("Sighted dead on at %s, you are also dead on again "
                         "at %s." % (_yd(target), _yd(traj.far_zero())))
            else:
                traj = solver.solve(target, max_range)
                extra = ""
            self.trajectory = traj
            self.show(traj, solver, extra)
            self.state["target_%s" % self.mode] = self.fields["target"].value
            self.save_state()
        except (ValueError, RuntimeError, ZeroDivisionError) as exc:
            self.show_error(str(exc))
        except Exception:                       # noqa: BLE001 - never die on the line
            self.show_error("Unexpected problem:\n%s"
                            % traceback.format_exc(limit=2))

    def show_error(self, message):
        self.near_box[1].text = "--"
        self.far_box[1].text = "--"
        self.result_title.text = "Could not solve"
        self.notes_label.text = message
        self.notes_label.color = BAD
        self.table_grid.clear_widgets()
        self.sm.current = "result"
        self.nav_buttons["result"].state = "down"

    def show(self, traj, solver, extra=""):
        from kivy.factory import Factory

        zeros = traj.zeros()
        near = zeros[0] if zeros else None
        far = zeros[-1] if len(zeros) > 1 else None
        self.near_box[1].text = "%.0f" % near if near is not None else "--"
        self.far_box[1].text = "%.0f" % far if far is not None else "--"

        load, atm = traj.load, traj.atmosphere
        self.result_title.text = ("%s  |  %s BC %.3f  |  %.0f fps  |  air %.0f%% "
                                  "of standard"
                                  % (load.name, load.drag_model, load.bc,
                                     load.muzzle_velocity,
                                     atm.density_ratio * 100))

        apex_r, apex_h = traj.max_ordinate()
        rows = [("Highest above line of sight", "%+.1f in at %.0f yd"
                 % (apex_h, apex_r), TEXT),
                ("Bore angle above sight line", "%.1f MOA"
                 % traj.launch_angle_moa, TEXT)]
        for r in (100, 200, 300, 500):
            if r <= traj.max_range_yd:
                p = traj.at(r)
                rows.append(("Drop at %d yd" % r,
                             "%+.1f in   %+.1f MOA" % (p.drop_in, p.drop_moa),
                             TEXT))
        tr_r = traj.transonic_range()
        if tr_r:
            rows.append(("Goes transonic", "%.0f yd" % tr_r, MUTED))
        if traj.stability is not None:
            tint = GOOD if traj.stability >= 1.4 else BAD
            rows.append(("Gyroscopic stability Sg", "%.2f" % traj.stability, tint))

        card = self.stats_card
        card.clear_widgets()
        card.add_widget(Factory.SectionLabel(text="TRAJECTORY"))
        for label, value, tint in rows:
            card.add_widget(StatRow(label=label, value=value, tint=list(tint)))

        notes = []
        lobbed = traj.launch_angle_moa > 20.0
        if extra and not lobbed:
            notes.append(extra)
        if lobbed:
            pass
        elif near is not None and far is None:
            notes.append("This zero only crosses the line of sight once: the "
                         "bullet is still climbing when it reaches your aiming "
                         "point, so there is no second crossing to confirm.")
        elif near is not None:
            notes.append("Confirm on paper at %s if that is all the room you "
                         "have; a hit there means you are on at %s."
                         % (_yd(near), _yd(far)))
        if traj.launch_angle_moa > 20.0:
            notes.append("The bore has to be lifted %.0f MOA to reach that "
                         "zero, which is lobbing rather than shooting. This "
                         "cartridge does not have the reach for it -- pick a "
                         "closer zero." % traj.launch_angle_moa)
        if traj.stability is not None and traj.stability < 1.4:
            notes.append("Stability is marginal for this twist, so the real BC "
                         "will be lower than the number entered and the drop "
                         "will be worse than shown.")
        notes.append("Advertised muzzle velocity is a test-barrel figure. "
                     "Verify on paper before you trust this past 300 yards.")
        self.notes_label.text = "\n\n".join(notes)
        self.notes_label.color = MUTED

        self._fill_table(traj)
        self.sm.current = "result"
        self.nav_buttons["result"].state = "down"

    def _fill_table(self, traj):
        grid = self.table_grid
        grid.clear_widgets()
        step = max(5.0, self.fields["step"].number(50))
        for p in traj.table(step):
            cells = ("%.0f" % p.range_yd,
                     "%+.1f" % p.drop_in,
                     "%+.1f" % p.drop_moa,
                     "%+.2f" % p.drop_mil,
                     "%+.1f" % p.windage_in,
                     "%.0f" % p.velocity_fps)
            for i, txt in enumerate(cells):
                grid.add_widget(Label(
                    text=txt, font_size=dp(13), size_hint_y=None,
                    height=dp(30),
                    color=ACCENT if i == 0 else (
                        MUTED if p.mach < 1.0 else TEXT),
                    bold=(i == 0)))


def _yd(v):
    return "--" if v is None else "%.0f yd" % v


if __name__ == "__main__":
    BallisticCalculatorApp().run()
