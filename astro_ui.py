"""Polished Kivy dashboard for AstroTrinity Ultra."""
from kivy.app import App
from kivy.metrics import dp
from kivy.utils import platform
from kivy.core.window import Window
from kivy.graphics import Color, RoundedRectangle
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

BG = (0.035, 0.055, 0.12, 1)
PANEL = (0.075, 0.105, 0.20, 1)
PANEL_ALT = (0.105, 0.13, 0.25, 1)
ACCENT = (0.36, 0.30, 0.98, 1)
CYAN = (0.15, 0.78, 0.88, 1)
TEXT = (0.94, 0.96, 1, 1)
MUTED = (0.66, 0.71, 0.82, 1)

class Surface(BoxLayout):
    def __init__(self, color=PANEL, radius=18, **kwargs):
        super().__init__(**kwargs)
        with self.canvas.before:
            self._color = Color(*color)
            self._shape = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(radius)])
        self.bind(pos=self._sync, size=self._sync)

    def _sync(self, *_):
        self._shape.pos, self._shape.size = self.pos, self.size

def label(text, size=14, color=TEXT, height=None, bold=False):
    return Label(text=text, color=color, font_size=dp(size), bold=bold,
                 halign="left", valign="middle", size_hint_y=None,
                 height=dp(height or max(28, size * 1.8)))

class AstroDashboard(BoxLayout):
    def __init__(self, app_name, version, name_calc, date_calc, **kwargs):
        super().__init__(orientation="vertical", spacing=dp(12), padding=dp(16), **kwargs)
        self.version, self.name_calc, self.date_calc = version, name_calc, date_calc
        with self.canvas.before:
            Color(*BG)
            self._background = RoundedRectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync_bg, size=self._sync_bg)
        self._show_home()

    def _sync_bg(self, *_):
        self._background.pos, self._background.size = self.pos, self.size

    def _button(self, text, callback, color=ACCENT):
        button = Button(text=text, size_hint_y=None, height=dp(48),
                        background_normal="", background_down="",
                        background_color=color, color=TEXT, bold=True,
                        font_size=dp(14))
        button.bind(on_release=callback)
        return button

    def _show_home(self, *_):
        self.clear_widgets()
        scroll = ScrollView(do_scroll_x=False)
        page = BoxLayout(orientation="vertical", spacing=dp(12), size_hint_y=None)
        page.bind(minimum_height=page.setter("height"))
        hero = Surface(orientation="vertical", padding=dp(18), spacing=dp(7),
                       size_hint_y=None, height=dp(176), color=PANEL_ALT)
        hero.add_widget(label("✦  ASTROULTRA", 13, CYAN, 24, True))
        hero.add_widget(label("Your personal cosmic workspace", 23, TEXT, 62, True))
        hero.add_widget(label("Explore numerology tools and personal insights.", 13, MUTED, 42))
        hero.add_widget(label(f"VERSION {self.version}  •  PRIVATE GUEST MODE", 10, CYAN, 24, True))
        page.add_widget(hero)
        page.add_widget(label("YOUR WORKSPACE", 12, MUTED, 28, True))
        grid = BoxLayout(spacing=dp(10), size_hint_y=None, height=dp(104))
        for number, title, tint in (("01", "Name\nNumerology", ACCENT),
                                    ("02", "Life Path\nNumber", (0.08, 0.48, 0.60, 1))):
            tile = Surface(orientation="vertical", padding=dp(12), spacing=dp(4), color=tint)
            tile.add_widget(label(number, 20, TEXT, 30, True))
            tile.add_widget(label(title, 13, TEXT, 48, True))
            grid.add_widget(tile)
        page.add_widget(grid)
        page.add_widget(label("QUICK ACTIONS", 12, MUTED, 28, True))
        page.add_widget(self._button("✧  Name numerology", self._show_name))
        page.add_widget(self._button("☾  Life path calculator", self._show_date, (0.10, 0.42, 0.57, 1)))
        info = Surface(orientation="vertical", padding=dp(14), spacing=dp(5),
                       size_hint_y=None, height=dp(110))
        info.add_widget(label("Private by design", 15, TEXT, 28, True))
        info.add_widget(label("Calculations run locally. Guest mode does not save your name or date of birth.", 12, MUTED, 55))
        page.add_widget(info)
        page.add_widget(Widget(size_hint_y=None, height=dp(8)))
        scroll.add_widget(page)
        self.add_widget(scroll)

    def _show_calculator(self, heading, hint, callback, placeholder):
        self.clear_widgets()
        page = BoxLayout(orientation="vertical", spacing=dp(12))
        page.add_widget(self._button("←  Dashboard", self._show_home, PANEL_ALT))
        page.add_widget(label(heading, 24, TEXT, 54, True))
        page.add_widget(label(hint, 13, MUTED, 48))
        self.entry = TextInput(hint_text=placeholder, multiline=False,
                               size_hint_y=None, height=dp(54),
                               padding=(dp(14), dp(14)),
                               background_normal="", background_active="",
                               background_color=PANEL_ALT, foreground_color=TEXT,
                               hint_text_color=MUTED, cursor_color=CYAN, font_size=dp(17))
        page.add_widget(self.entry)
        page.add_widget(self._button("Calculate", callback))
        self.result = Surface(orientation="vertical", padding=dp(16),
                              size_hint_y=None, height=dp(112))
        self.result.add_widget(label("Your result will appear here.", 15, MUTED, 72))
        page.add_widget(self.result)
        page.add_widget(Widget())
        self.add_widget(page)

    def _show_name(self, *_):
        self._show_calculator("Name numerology", "Enter a name to calculate its numerology number.",
                              self._calculate_name, "Your name")

    def _show_date(self, *_):
        self._show_calculator("Life path number", "Use date format DDMMYYYY (example: 14021990).",
                              self._calculate_date, "DDMMYYYY")

    def _set_result(self, message):
        self.result.clear_widgets()
        self.result.add_widget(label(message, 16, TEXT, 78, True))

    def _calculate_name(self, *_):
        value = self.entry.text.strip()
        if not value:
            self._set_result("Please enter a name first.")
            return
        self._set_result(f"Your name number is  {self.name_calc(value)}\nFor reflection and entertainment.")

    def _calculate_date(self, *_):
        result = self.date_calc(self.entry.text.strip())
        if result is None:
            self._set_result("Please enter a valid date in DDMMYYYY format.")
            return
        self._set_result(f"Your life path number is  {result}\nFor reflection and entertainment.")

def launch(app_name, version, name_calc, date_calc):
    class AstroUltraApp(App):
        def build(self):
            self.title = app_name
            if platform not in ("android", "ios"):
                Window.size = (430, 820)
            Window.clearcolor = BG
            return AstroDashboard(app_name, version, name_calc, date_calc)
    AstroUltraApp().run()
