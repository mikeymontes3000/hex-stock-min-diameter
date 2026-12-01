#!/usr/bin/env python3
"""
Hex Stock Calculator (desktop)
==============================
Two shop calculators in one window, matching the web app in ../index.html.

Stock diameter
    Minimum round bar diameter needed to machine a hex of a given
    flat-to-flat (AF) size, with a buffer between the hex corners and the
    outside of the bar.

        Across corners = AF x 2/sqrt(3)
        Min Diameter   = Across corners + 2 x buffer

Bar quantity
    How many bars a run of parts needs.

        Min length required = (T/L + blade thickness) x qty
        Parts per bar       = whole (T/L + blade thickness) lengths in one bar
        Bars required       = qty / parts per bar, rounded up

Live calculation, inch / mm, light / dark. The arithmetic lives in hexcalc.py.

Updates
    On start the app asks GitHub whether a newer release exists (updater.py).
    If one does, a bar offers to download the installer, check it against
    GitHub's SHA-256 and start it. Set HEXSTOCK_NO_UPDATE_CHECK=1 to turn the
    automatic check off.

To run (developer):
    pip install customtkinter
    python hex_min_diameter.py

To create a Windows .exe + installer (see README.md for full steps):
    1. python -m PyInstaller --onefile --windowed --name HexMinDia
           --collect-all customtkinter hex_min_diameter.py
    2. Compile HexMinDia.iss with Inno Setup -> HexMinDia_Setup.exe
"""

import math
import os
import queue
import sys
import threading
import tkinter as tk
import tkinter.font as tkfont
import webbrowser

import customtkinter as ctk

import hexcalc as hc
import updater
from version import __version__

# -----------------------------------------------------------------------------
# High DPI awareness for sharp rendering on Windows 11 / high-DPI displays
# -----------------------------------------------------------------------------
try:
    from ctypes import windll
    windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    try:
        from ctypes import windll
        windll.user32.SetProcessDPIAware()
    except Exception:
        pass

# Follow the Windows light / dark setting until the switch is used.
ctk.set_appearance_mode("System")

MM_PER_IN = 25.4
M_PER_FT = 0.3048

# -----------------------------------------------------------------------------
# Colours, as (light, dark). The page is the bench: quiet greys. The sheet is
# the one loud thing: layout-fluid blue with bright scribed lines, and amber
# for anything you lose or allow for (corner buffer, blade cuts, drop).
# -----------------------------------------------------------------------------
PAGE = ("#e7eaec", "#0e1419")
FIELD = ("#ffffff", "#18212a")
INK = ("#17212b", "#e5eaee")
MUTED = ("#56636e", "#96a3ae")
LINE = ("#c5ccd2", "#2c3843")
ACCENT = ("#1f3a93", "#a3b6ff")
ON_ACCENT = ("#ffffff", "#0e1419")
BAD = ("#b3261e", "#ff8a80")

SHEET = "#1f3a93"
SCRIBE = "#eaf0f8"
ALLOW = "#f6b94b"


def _scribe(amount: float) -> str:
    """The scribe colour laid over the sheet at the given strength (0-1)."""
    mix = []
    for i in (1, 3, 5):
        base, top = int(SHEET[i:i + 2], 16), int(SCRIBE[i:i + 2], 16)
        mix.append(round(base + (top - base) * amount))
    return "#{:02x}{:02x}{:02x}".format(*mix)


SCRIBE_DIM = _scribe(0.68)    # secondary text on the sheet
SCRIBE_LINE = _scribe(0.30)   # title block rules
THIN = _scribe(0.85)          # dimension lines
CENTRE = _scribe(0.45)        # centre lines
HATCH = _scribe(0.32)         # stock that gets machined away
PART = _scribe(0.14)          # the finished hex
PART_FILL = _scribe(0.20)     # parts along a bar

# Defaults are in inch units (bar length in feet).
DEFAULTS = {"hex": "0.750", "buf": "0.020", "tl": "2.500", "blade": "0.125", "qty": "100", "bar": "12"}
KIND = {"hex": "len", "buf": "len", "tl": "len", "blade": "len", "qty": "count", "bar": "bar"}
TOOLS = {"stock": ("hex", "buf"), "bars": ("tl", "blade", "qty", "bar")}

INCH_SIZES = [n / 16 for n in (4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 20, 22, 24, 26, 28, 30, 32)]
MM_SIZES = [8, 10, 11, 13, 14, 16, 17, 18, 19, 21, 22, 24, 27, 30, 32, 36, 41, 46, 50]
CHIPS_PER_ROW = 8

# The drawings are laid out in this space and scaled to fit their canvas.
DRAW_W, DRAW_H = 360, 250


def trim_zeros(text: str) -> str:
    return text.rstrip("0").rstrip(".") if "." in text else text


def count(n: int) -> str:
    return f"{n:,}"


def plural(n: int, word: str) -> str:
    return f"{count(n)} {word}{'' if n == 1 else 's'}"


class Sketch:
    """Draws on a canvas in the DRAW_W x DRAW_H space, scaled to fit and centred."""

    def __init__(self, canvas: tk.Canvas, font_for_size):
        self.canvas = canvas
        self.width = max(canvas.winfo_width(), 1)
        self.height = max(canvas.winfo_height(), 1)
        self.scale = min(self.width / DRAW_W, self.height / DRAW_H)
        self.ox = (self.width - DRAW_W * self.scale) / 2
        self.oy = (self.height - DRAW_H * self.scale) / 2
        self.font = font_for_size(max(8, round(13.5 * self.scale)))
        self.descent = self.font.metrics("descent")

    def _x(self, v):
        return self.ox + v * self.scale

    def _y(self, v):
        return self.oy + v * self.scale

    def _flat(self, points):
        flat = []
        for px, py in points:
            flat += [self._x(px), self._y(py)]
        return flat

    def line(self, points, color, width=0.9, dash=None):
        options = {"fill": color, "width": max(1.0, width * self.scale)}
        if dash:
            options["dash"] = dash
        self.canvas.create_line(*self._flat(points), **options)

    def polygon(self, points, fill="", outline="", width=0.0):
        self.canvas.create_polygon(*self._flat(points), fill=fill, outline=outline,
                                   width=width * self.scale if outline else 0)

    def rect(self, x0, y0, x1, y1, fill="", outline="", width=0.0):
        self.canvas.create_rectangle(self._x(x0), self._y(y0), self._x(x1), self._y(y1), fill=fill,
                                     outline=outline, width=width * self.scale if outline else 0)

    def circle(self, cx, cy, r, fill="", outline="", width=0.0):
        self.canvas.create_oval(self._x(cx - r), self._y(cy - r), self._x(cx + r), self._y(cy + r), fill=fill,
                                outline=outline, width=width * self.scale if outline else 0)

    def arrow(self, x, y, angle, color=SCRIBE):
        """Arrowhead with its tip at (x, y), pointing along `angle`."""
        length, half = 9, 2.8
        bx, by = x - length * math.cos(angle), y - length * math.sin(angle)
        px, py = -math.sin(angle) * half, math.cos(angle) * half
        self.polygon([(x, y), (bx + px, by + py), (bx - px, by - py)], fill=color)

    def text(self, x, baseline, text, color=SCRIBE, anchor="w"):
        """Text with its baseline at `baseline`; anchor is "w", "middle" or "e"."""
        tk_anchor = {"w": "sw", "middle": "s", "e": "se"}[anchor]
        self.canvas.create_text(self._x(x), self._y(baseline) + self.descent, text=text, fill=color,
                                font=self.font, anchor=tk_anchor)

    def text_pair(self, x, baseline, first, second, anchor="middle"):
        """A value followed by a dimmer label, placed as one piece of text."""
        w1 = self.font.measure(first + " ")
        total = w1 + self.font.measure(second)
        left = self._x(x) - {"w": 0, "middle": total / 2, "e": total}[anchor]
        y = self._y(baseline) + self.descent
        self.canvas.create_text(left, y, text=first, fill=SCRIBE, font=self.font, anchor="sw")
        self.canvas.create_text(left + w1, y, text=second, fill=SCRIBE_DIM, font=self.font, anchor="sw")

    def message(self, text):
        self.canvas.create_text(self.width / 2, self.height / 2, text=text, fill=SCRIBE_DIM, font=self.font,
                                width=self.width * 0.8, justify="center")

    def hatch_ring(self, cx, cy, radius, hex_radius, color=HATCH, spacing=6):
        """45-degree hatching between a circle and the hex inside it."""
        apothem = hex_radius * math.cos(math.pi / 6)
        root = math.sqrt(0.5)
        ux, uy = root, -root   # along a hatch line
        nx, ny = root, root    # from one hatch line to the next
        normals = [(math.cos(math.radians(60 * i)), math.sin(math.radians(60 * i))) for i in range(6)]
        steps = int(radius // spacing)
        for k in range(-steps, steps + 1):
            d = spacing * k
            half = math.sqrt(max(radius * radius - d * d, 0.0))
            lo, hi = -half, half   # the stretch of this line that lies inside the hex
            crosses_hex = True
            for mx, my in normals:
                along = mx * ux + my * uy
                across = (mx * nx + my * ny) * d
                if abs(along) < 1e-12:
                    if across > apothem:
                        crosses_hex = False
                        break
                    continue
                t = (apothem - across) / along
                if along > 0:
                    hi = min(hi, t)
                else:
                    lo = max(lo, t)
            pieces = [(-half, lo), (hi, half)] if crosses_hex and lo < hi else [(-half, half)]
            for a, b in pieces:
                if b - a > 0.5:
                    self.line([(cx + nx * d + ux * a, cy + ny * d + uy * a),
                               (cx + nx * d + ux * b, cy + ny * d + uy * b)], color, 0.8)

    def hatch_rect(self, x0, y0, x1, y1, color=ALLOW, spacing=5):
        """45-degree hatching inside a rectangle."""
        step = spacing * math.sqrt(2)
        c = x0 + y0 + step / 2
        while c < x1 + y1:
            xs, xe = max(x0, c - y1), min(x1, c - y0)
            if xe - xs > 0.3:
                self.line([(xs, c - xs), (xe, c - xe)], color, 0.9)
            c += step


class HexStockApp(ctk.CTk):
    def __init__(self, check_updates: bool = True):
        super().__init__(fg_color=PAGE)
        self.title("Hex Stock Calculator")

        # Open at a comfortable size, but never larger than the screen.
        try:
            scaling = self._get_window_scaling()
        except Exception:
            scaling = 1.0
        width = min(1120, int((self.winfo_screenwidth() - 80) / scaling))
        height = min(960, int((self.winfo_screenheight() - 120) / scaling))
        self.geometry(f"{width}x{height}")
        self.minsize(min(980, width), min(560, height))

        self.unit = "in"
        # Each field keeps what was typed per unit, so in -> mm -> in gives back exactly what you typed.
        self.vals = {}
        for name in DEFAULTS:
            self._set_default(name)

        self.family = self._pick_family()
        # Plain tk widgets (the canvases and title block) are not scaled by customtkinter, so do it here.
        self._ui_scale = ctk.ScalingTracker.get_widget_scaling(self)
        self._fonts = {}
        self._canvas_fonts = {}
        self._setting = False        # True while the app itself is writing to the entry fields
        self._redraw_job = None
        self._stock = None           # (result, AF text, buffer text, has buffer) for the drawing
        self._bars = None            # (result, bar length text) or a message string
        self._chip_unit = None
        self.vars, self.entries, self.errors, self.unit_labels, self.messages = {}, {}, {}, {}, {}
        self.chip_buttons = []

        # Updates. Network work happens on a background thread and reports back through the queue,
        # because tkinter may only be touched from the main thread.
        self._update = None          # the newer release, once one is found
        self._update_busy = False    # a check or a download is running
        self._update_queue = queue.Queue()
        # Only the installed Windows app replaces itself; anything else is sent to the download page.
        self._can_self_install = sys.platform == "win32" and bool(getattr(sys, "frozen", False))

        self._build_ui()
        self._render_all()
        if check_updates and not os.environ.get("HEXSTOCK_NO_UPDATE_CHECK"):
            self.after(1500, self._check_for_updates)

    # ------------------------------------------------------------------
    # Fonts
    # ------------------------------------------------------------------
    def _pick_family(self) -> str:
        """A DIN-style face, as on engineering drawings: Bahnschrift ships with Windows 10 and 11."""
        available = {name.lower() for name in tkfont.families(self)}
        for family in ("Barlow Semi Condensed", "Bahnschrift SemiCondensed", "Bahnschrift", "Segoe UI"):
            if family.lower() in available:
                return family
        return "Segoe UI"

    def px(self, value) -> int:
        return round(value * self._ui_scale)

    def font(self, size: int, weight: str = "normal") -> ctk.CTkFont:
        key = (size, weight)
        if key not in self._fonts:
            self._fonts[key] = ctk.CTkFont(family=self.family, size=size, weight=weight)
        return self._fonts[key]

    def _canvas_font(self, pixels: int) -> tkfont.Font:
        # Kept for the life of the window: canvas text loses its font if the Font object is collected.
        if pixels not in self._canvas_fonts:
            self._canvas_fonts[pixels] = tkfont.Font(root=self, family=self.family, size=-pixels)
        return self._canvas_fonts[pixels]

    # ------------------------------------------------------------------
    # State and formatting
    # ------------------------------------------------------------------
    def _set_default(self, name):
        self.vals[name] = {"in": DEFAULTS[name], "mm": None}
        if self.unit == "mm":
            self.vals[name]["mm"] = self._convert(name, DEFAULTS[name], "mm")

    @staticmethod
    def _convert(name, text, to):
        n = hc.parse_number(text)
        if KIND[name] == "count" or math.isnan(n):
            return text
        if KIND[name] == "bar":
            return trim_zeros(f"{n * M_PER_FT:.4f}" if to == "mm" else f"{n / M_PER_FT:.3f}")
        return f"{n * MM_PER_IN:.3f}" if to == "mm" else f"{n / MM_PER_IN:.4f}"

    def _bar_unit(self):
        return "ft" if self.unit == "in" else "m"

    def _fmt_dia(self, n):
        return f"{n:.4f}" if self.unit == "in" else f"{n:.3f}"

    def _fmt_len(self, n):
        return f"{n:,.3f}" if self.unit == "in" else f"{n:,.2f}"

    def _fmt_input(self, n):
        if self.unit == "in":
            text = f"{n:.4f}"
            return text[:-1] if text.endswith("0") else text
        return trim_zeros(f"{n:.3f}")

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------
    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=24, pady=(14, 6))
        top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(top, text="Hex stock calculator", font=self.font(19, "bold"),
                     text_color=INK).grid(row=0, column=0, sticky="w")

        units = ctk.CTkFrame(top, fg_color=FIELD, border_width=1, border_color=LINE, corner_radius=4)
        units.grid(row=0, column=1, padx=(0, 16))
        self.unit_buttons = {}
        for i, unit in enumerate(("in", "mm")):
            button = ctk.CTkButton(units, text=unit, width=46, height=30, corner_radius=3, border_width=0,
                                   font=self.font(14), command=lambda u=unit: self._set_unit(u))
            button.grid(row=0, column=i, padx=(3, 0) if i == 0 else (0, 3), pady=3)
            self.unit_buttons[unit] = button

        self.theme_switch = ctk.CTkSwitch(top, text="Dark", width=70, font=self.font(14), text_color=INK,
                                          progress_color=ACCENT, command=self._toggle_theme)
        if ctk.get_appearance_mode() == "Dark":
            self.theme_switch.select()
        self.theme_switch.grid(row=0, column=2)

        # The body scrolls, so nothing is cut off on a small or heavily scaled screen.
        body = ctk.CTkScrollableFrame(self, fg_color="transparent")
        body.grid(row=2, column=0, sticky="nsew", padx=(12, 4), pady=(0, 8))
        body.grid_columnconfigure(0, weight=1, uniform="tool")
        body.grid_columnconfigure(2, weight=1, uniform="tool")
        ctk.CTkFrame(body, width=1, fg_color=LINE, corner_radius=0).grid(row=0, column=1, sticky="ns", padx=20, pady=4)

        self._build_stock(body)
        self._build_bars(body)
        self._build_update_bar()
        self._build_footer()

    def _quiet_button(self, parent, text, command, size=14, height=32):
        return ctk.CTkButton(parent, text=text, height=height, corner_radius=4, border_width=1,
                             fg_color="transparent", border_color=LINE, hover_color=LINE, text_color=INK,
                             text_color_disabled=MUTED, font=self.font(size), command=command)

    def _build_update_bar(self):
        """Shown above the calculators only when a newer version has been found."""
        bar = ctk.CTkFrame(self, fg_color=FIELD, border_width=1, border_color=ACCENT, corner_radius=4)
        bar.grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 10))
        bar.grid_columnconfigure(0, weight=1)
        self.update_text = ctk.CTkLabel(bar, text="", font=self.font(15), text_color=INK, height=0,
                                        anchor="w", justify="left", wraplength=520)
        self.update_text.grid(row=0, column=0, sticky="w", padx=(14, 12), pady=12)
        self.update_primary = ctk.CTkButton(bar, text="Update now", height=32, corner_radius=4,
                                            fg_color=ACCENT, hover_color=ACCENT, text_color=ON_ACCENT,
                                            text_color_disabled=ON_ACCENT, font=self.font(14, "bold"),
                                            command=self._update_primary_clicked)
        self.update_primary.grid(row=0, column=1, padx=(0, 8), pady=10)
        self.update_secondary = self._quiet_button(bar, "What's new", self._open_update_page)
        self.update_secondary.grid(row=0, column=2, padx=(0, 8), pady=10)
        self.update_dismiss = self._quiet_button(bar, "Not now", self._hide_update_bar)
        self.update_dismiss.grid(row=0, column=3, padx=(0, 10), pady=10)
        bar.grid_remove()
        self.update_bar = bar

    def _build_footer(self):
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=3, column=0, sticky="ew", padx=24, pady=(0, 10))
        ctk.CTkLabel(footer, text=f"Version {__version__}", font=self.font(13), text_color=MUTED,
                     height=0).grid(row=0, column=0)
        self.check_button = self._quiet_button(footer, "Check for updates",
                                               lambda: self._check_for_updates(manual=True), size=13, height=26)
        self.check_button.grid(row=0, column=1, padx=12)
        self.update_status = ctk.CTkLabel(footer, text="", font=self.font(13), text_color=MUTED, height=0)
        self.update_status.grid(row=0, column=2, sticky="w")

    def _tool(self, body, column, title):
        """A calculator column: heading, then the blue sheet (drawing above a title block)."""
        tool = ctk.CTkFrame(body, fg_color="transparent")
        tool.grid(row=0, column=column, sticky="new", padx=12, pady=(4, 12))
        tool.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(tool, text=title, font=self.font(18, "bold"), text_color=INK,
                     height=0).grid(row=0, column=0, sticky="w", pady=(0, 10))

        sheet = ctk.CTkFrame(tool, fg_color=SHEET, corner_radius=4)
        sheet.grid(row=1, column=0, sticky="ew")
        sheet.grid_columnconfigure(0, weight=1)
        block = tk.Frame(sheet, bg=SHEET, highlightthickness=1, highlightbackground=SCRIBE_LINE,
                         highlightcolor=SCRIBE_LINE)
        block.grid(row=0, column=0, sticky="ew", padx=self.px(6), pady=self.px(6))
        block.grid_columnconfigure(0, weight=1, uniform="cell")
        block.grid_columnconfigure(2, weight=1, uniform="cell")

        canvas = tk.Canvas(block, bg=SHEET, highlightthickness=0, bd=0, height=self.px(DRAW_H))
        canvas.grid(row=0, column=0, columnspan=3, sticky="ew")
        canvas.bind("<Configure>", self._schedule_redraw)
        return tool, block, canvas

    @staticmethod
    def _rule(block, row, column=0, columnspan=3, vertical=False):
        rule = tk.Frame(block, bg=SCRIBE_LINE, width=1, height=1)
        rule.grid(row=row, column=column, columnspan=columnspan, sticky="ns" if vertical else "ew")
        return rule

    def _cell(self, block, row, column, columnspan, caption, main=False):
        """One title-block cell: caption, value and an optional small second line."""
        cell = tk.Frame(block, bg=SHEET)
        cell.grid(row=row, column=column, columnspan=columnspan, sticky="nsew", padx=self.px(12),
                  pady=(self.px(8), self.px(10)))
        caption_label = ctk.CTkLabel(cell, text=caption, font=self.font(13), text_color=SCRIBE_DIM,
                                     fg_color=SHEET, height=0, anchor="w")
        caption_label.grid(row=0, column=0, columnspan=2, sticky="w")
        value_font = self.font(40 if main else 19, "bold")
        value = ctk.CTkLabel(cell, text="–", font=value_font, text_color=SCRIBE, fg_color=SHEET,
                             height=0, anchor="w")
        value.grid(row=1, column=0, sticky="sw")
        extra_font = self.font(18 if main else 13)
        extra = ctk.CTkLabel(cell, text="", font=extra_font, text_color=SCRIBE if main else SCRIBE_DIM,
                             fg_color=SHEET, height=0, anchor="w")
        if main:
            # Unit beside the big number, sitting on the same baseline.
            nudge = max(0, value_font.metrics("descent") - extra_font.metrics("descent"))
            extra.grid(row=1, column=1, sticky="sw", padx=(8, 0), pady=(0, nudge))
        else:
            extra.grid(row=2, column=0, sticky="w")
        return caption_label, value, extra

    def _field(self, parent, row, column, name, label, message):
        wrap = ctk.CTkFrame(parent, fg_color="transparent")
        wrap.grid(row=row, column=column, sticky="new", padx=(0, 8) if column == 0 else (8, 0), pady=(0, 12))
        wrap.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(wrap, text=label, font=self.font(14), text_color=INK, height=0,
                     anchor="w").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 5))
        var = ctk.StringVar(value=self.vals[name][self.unit])
        entry = ctk.CTkEntry(wrap, textvariable=var, height=42, corner_radius=4, border_width=1,
                             fg_color=FIELD, border_color=LINE, text_color=INK, font=self.font(19),
                             justify="right")
        entry.grid(row=1, column=0, sticky="ew")
        unit = ctk.CTkLabel(wrap, text="pcs" if KIND[name] == "count" else "", font=self.font(14),
                            text_color=MUTED, width=30, anchor="w")
        unit.grid(row=1, column=1, padx=(8, 0))
        error = ctk.CTkLabel(wrap, text=message, font=self.font(13), text_color=BAD, height=0, anchor="w")
        error.grid(row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))
        error.grid_remove()   # shown only while the value is invalid

        var.trace_add("write", lambda *_: self._typed(name))
        self.vars[name], self.entries[name], self.errors[name], self.unit_labels[name] = var, entry, error, unit
        self.messages[name] = message

    def _working(self, tool, row, description, reset_text, reset_tool):
        rule = ctk.CTkFrame(tool, height=1, fg_color=LINE, corner_radius=0)
        rule.grid(row=row, column=0, sticky="ew", pady=(6, 12))
        ctk.CTkLabel(tool, text=description, font=self.font(14), text_color=MUTED, height=0, anchor="w",
                     justify="left", wraplength=430).grid(row=row + 1, column=0, sticky="w")
        math_label = ctk.CTkLabel(tool, text="", font=self.font(14), text_color=INK, height=0, anchor="w",
                                  justify="left")
        math_label.grid(row=row + 2, column=0, sticky="w", pady=(8, 0))
        self._quiet_button(tool, reset_text, lambda: self._reset(reset_tool)).grid(
            row=row + 3, column=0, sticky="w", pady=(12, 0))
        return math_label

    def _build_stock(self, body):
        tool, block, self.stock_canvas = self._tool(body, 0, "Stock diameter")
        self._rule(block, 1)
        _, self.dia_value, self.dia_unit = self._cell(block, 2, 0, 3, "Min stock diameter", main=True)
        self._rule(block, 3)
        _, self.ac_value, _ = self._cell(block, 4, 0, 1, "Across corners")
        self._rule(block, 4, column=1, columnspan=1, vertical=True)
        self.next_caption, self.next_value, self.next_small = self._cell(block, 4, 2, 1, "Next 1/16 in up")

        fields = ctk.CTkFrame(tool, fg_color="transparent")
        fields.grid(row=2, column=0, sticky="ew", pady=(16, 0))
        fields.grid_columnconfigure(0, weight=1, uniform="field")
        fields.grid_columnconfigure(1, weight=1, uniform="field")
        self._field(fields, 0, 0, "hex", "Hex size, across flats", "Enter a size above 0")
        self._field(fields, 0, 1, "buf", "Corner buffer", "Enter 0 or more")

        ctk.CTkLabel(tool, text="Common hex sizes", font=self.font(13), text_color=MUTED, height=0,
                     anchor="w").grid(row=3, column=0, sticky="w", pady=(0, 5))
        self.chips = ctk.CTkFrame(tool, fg_color="transparent")
        self.chips.grid(row=4, column=0, sticky="w")

        self.stock_math = self._working(
            tool, 5,
            "The smallest round bar that cleans up to this hex, leaving the buffer between each corner "
            "and the outside of the bar.",
            "Reset stock diameter", "stock")

    def _build_bars(self, body):
        tool, block, self.bars_canvas = self._tool(body, 2, "Bar quantity")
        self._rule(block, 1)
        _, self.bars_value, self.bars_unit = self._cell(block, 2, 0, 3, "Bars required", main=True)
        self._rule(block, 3)
        _, self.len_value, self.len_small = self._cell(block, 4, 0, 1, "Min length required")
        self._rule(block, 4, column=1, columnspan=1, vertical=True)
        _, self.ppb_value, _ = self._cell(block, 4, 2, 1, "Parts per bar")
        self.note_rule = self._rule(block, 5)
        self.note = ctk.CTkLabel(block, text="", font=self.font(14), text_color=ALLOW, fg_color=SHEET, height=0,
                                 anchor="w", justify="left", wraplength=430)
        self.note.grid(row=6, column=0, columnspan=3, sticky="w", padx=12, pady=(8, 10))
        self.note_rule.grid_remove()
        self.note.grid_remove()

        fields = ctk.CTkFrame(tool, fg_color="transparent")
        fields.grid(row=2, column=0, sticky="ew", pady=(16, 0))
        fields.grid_columnconfigure(0, weight=1, uniform="field")
        fields.grid_columnconfigure(1, weight=1, uniform="field")
        self._field(fields, 0, 0, "tl", "Part total length (T/L)", "Enter a length above 0")
        self._field(fields, 0, 1, "blade", "Blade thickness", "Enter 0 or more")
        self._field(fields, 1, 0, "qty", "Quantity", "Enter a whole number, 1 or more")
        self._field(fields, 1, 1, "bar", "Bar length", "Enter a length above 0")

        self.bars_math = self._working(
            tool, 3,
            "Each part uses its total length plus one blade thickness. Bars are counted in whole parts, "
            "because a part can't run across two bars.",
            "Reset bar quantity", "bars")

    # ------------------------------------------------------------------
    # Events
    # ------------------------------------------------------------------
    def _toggle_theme(self):
        ctk.set_appearance_mode("Dark" if self.theme_switch.get() else "Light")

    def _typed(self, name):
        if self._setting:
            return
        self.vals[name][self.unit] = self.vars[name].get()
        self.vals[name]["mm" if self.unit == "in" else "in"] = None
        if name in TOOLS["stock"]:
            self._render_stock()
            self._render_chips()
        else:
            self._render_bars()

    def _show_values(self, names):
        self._setting = True
        try:
            for name in names:
                self.vars[name].set(self.vals[name][self.unit])
        finally:
            self._setting = False

    def _set_unit(self, unit):
        if unit == self.unit:
            return
        for name in DEFAULTS:
            if self.vals[name][unit] is None:
                self.vals[name][unit] = self._convert(name, self.vals[name][self.unit], unit)
        self.unit = unit
        self._render_all()

    def _reset(self, tool):
        for name in TOOLS[tool]:
            self._set_default(name)
        self._show_values(TOOLS[tool])
        if tool == "stock":
            self._render_stock()
            self._render_chips()
        else:
            self._render_bars()

    def _pick_size(self, value):
        if self.unit == "in":
            text = f"{value:.4f}"
            text = text[:-1] if text.endswith("0") else text
        else:
            text = str(value)
        self.vars["hex"].set(text)   # goes through _typed like a keystroke

    def _schedule_redraw(self, _event=None):
        if self._redraw_job is not None:
            self.after_cancel(self._redraw_job)
        self._redraw_job = self.after(30, self._redraw)

    def _redraw(self):
        self._redraw_job = None
        self._draw_stock()
        self._draw_bars()

    # ------------------------------------------------------------------
    # Updates
    # ------------------------------------------------------------------
    def _check_for_updates(self, manual=False):
        """Ask GitHub for the latest release. Automatic checks stay silent unless they find one."""
        if self._update_busy:
            return
        self._update_busy = True
        self.check_button.configure(state="disabled")
        if manual:
            self.update_status.configure(text="Checking…")

        def work():
            try:
                updater.remove_old_downloads()
                self._update_queue.put(("checked", updater.check(), manual))
            except updater.UpdateError as error:
                self._update_queue.put(("check-failed", str(error), manual))
            except Exception:   # a failed check must never disturb the calculators
                self._update_queue.put(("check-failed", "The update check failed.", manual))

        threading.Thread(target=work, daemon=True).start()
        self._poll_update_queue()

    def _poll_update_queue(self):
        try:
            while True:
                event = self._update_queue.get_nowait()
                self._handle_update_event(*event)
        except queue.Empty:
            pass
        if self._update_busy:
            self.after(150, self._poll_update_queue)

    def _handle_update_event(self, kind, *data):
        if kind == "checked":
            update, manual = data
            self._update_busy = False
            self.check_button.configure(state="normal")
            if update is None:
                self.update_status.configure(text="You have the latest version." if manual else "")
            else:
                self.update_status.configure(text="")
                self._show_update(update)
        elif kind == "check-failed":
            message, manual = data
            self._update_busy = False
            self.check_button.configure(state="normal")
            self.update_status.configure(text=f"Couldn't check for updates. {message}" if manual else "")
        elif kind == "progress":
            (percent,) = data
            self.update_text.configure(text=f"Downloading version {self._update.version}… {percent}%")
        elif kind == "downloaded":
            (path,) = data
            self._update_busy = False
            # Say so first: Windows holds this window still while it asks for permission.
            self.update_text.configure(text="Starting the installer…")
            self.update_idletasks()
            try:
                updater.launch_installer(path)
            except updater.UpdateError as error:
                self._show_update_failure(str(error))
                return
            self.update_text.configure(text="The installer is starting. This window will close.")
            self.after(1500, self.destroy)
        elif kind == "download-failed":
            (message,) = data
            self._update_busy = False
            self._show_update_failure(message)

    def _show_update(self, update):
        self._update = update
        text = f"Version {update.version} is available. You have {__version__}."
        installs_here = self._can_self_install and update.can_install
        if self._can_self_install and not update.can_install:
            text += f" It can't be installed from here: {update.problem}"
        self.update_text.configure(text=text)
        self.update_primary.configure(text="Update now" if installs_here else "Open download page",
                                      state="normal")
        self.update_secondary.configure(text="What's new", state="normal")
        self.update_dismiss.configure(state="normal")
        if installs_here:
            self.update_secondary.grid()
        else:
            self.update_secondary.grid_remove()   # the primary button already opens that page
        self.update_bar.grid()

    def _show_update_failure(self, message):
        self.update_text.configure(text=f"{message} You can try again or get version "
                                        f"{self._update.version} from the download page.")
        self.update_primary.configure(text="Try again", state="normal")
        self.update_secondary.configure(text="Open download page", state="normal")
        self.update_secondary.grid()
        self.update_dismiss.configure(state="normal")

    def _hide_update_bar(self):
        self.update_bar.grid_remove()

    def _open_update_page(self):
        if self._update is not None:
            webbrowser.open(self._update.page_url)

    def _update_primary_clicked(self):
        update = self._update
        if update is None or self._update_busy:
            return
        if not (self._can_self_install and update.can_install):
            self._open_update_page()
            return
        self._update_busy = True
        for button in (self.update_primary, self.update_secondary, self.update_dismiss, self.check_button):
            button.configure(state="disabled")
        self.update_text.configure(text=f"Downloading version {update.version}…")
        self.update_primary.configure(text="Downloading…")
        last = [-1]

        def progress(received, total):
            percent = received * 100 // total
            if percent != last[0]:
                last[0] = percent
                self._update_queue.put(("progress", percent))

        def work():
            try:
                self._update_queue.put(("downloaded", updater.download(update, progress=progress)))
            except updater.UpdateError as error:
                self._update_queue.put(("download-failed", str(error)))
            except Exception:
                self._update_queue.put(("download-failed", "The download failed."))

        threading.Thread(target=work, daemon=True).start()
        self._poll_update_queue()

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------
    def _read(self, name):
        """The field's value, or None if it is empty or invalid. Marks invalid fields."""
        text = self.vars[name].get().strip()
        n = hc.parse_number(text)
        ok = not math.isnan(n)
        if ok:
            if name in ("buf", "blade"):
                ok = n >= 0
            elif name == "qty":
                ok = n >= 1 and text.isascii() and text.isdigit()
            else:
                ok = n > 0
        bad = text != "" and not ok
        self.entries[name].configure(border_color=BAD if bad else LINE)
        if bad:
            if "," not in text:
                message = self.messages[name]
            elif name == "qty":
                message = "Enter a whole number, without commas"
            else:
                message = "Use a decimal point, without commas"
            self.errors[name].configure(text=message)
            self.errors[name].grid()
        else:
            self.errors[name].grid_remove()
        if not ok:
            return None
        return int(n) if name == "qty" else n

    def _render_stock(self):
        af, buf = self._read("hex"), self._read("buf")
        if af is None or buf is None:
            self._stock = None
            self.dia_value.configure(text="–")
            self.dia_unit.configure(text="")
            self.ac_value.configure(text="–")
            self.next_value.configure(text="–")
            self.next_small.configure(text="")
            self.stock_math.configure(text="")
            self._draw_stock()
            return
        unit = self.unit
        res = hc.stock(af, buf)
        af_text, buf_text = self._fmt_input(af), self._fmt_input(buf)
        self._stock = (res, af_text, buf_text, buf > 0)
        self.dia_value.configure(text=self._fmt_dia(res.min_dia))
        self.dia_unit.configure(text=unit)
        self.ac_value.configure(text=f"{self._fmt_dia(res.across_corners)} {unit}")
        if unit == "in":
            nxt = hc.next_size_up(res.min_dia, 1 / 16)
            self.next_value.configure(text=f"{hc.fraction(nxt, 16)} in")
            self.next_small.configure(text=f"{nxt:.4f} in")
        else:
            self.next_value.configure(text=f"{hc.next_size_up(res.min_dia, 1):g} mm")
            self.next_small.configure(text="")
        self.stock_math.configure(text=(
            f"{af_text} × 1.1547 = {self._fmt_dia(res.across_corners)} {unit} across corners\n"
            f"{self._fmt_dia(res.across_corners)} + 2 × {buf_text} = {self._fmt_dia(res.min_dia)} {unit} min diameter"))
        self._draw_stock()

    def _render_bars(self):
        tl, blade, qty, bar = (self._read(name) for name in TOOLS["bars"])
        unit = self.unit

        def blank(message):
            self._bars = message
            self.bars_value.configure(text="–")
            self.bars_unit.configure(text="")
            self.len_value.configure(text="–")
            self.len_small.configure(text="")
            self.ppb_value.configure(text="–")
            self.note_rule.grid_remove()
            self.note.grid_remove()
            self.bars_math.configure(text="")

        if tl is None or blade is None or qty is None or bar is None:
            blank("Enter the part length, blade thickness, quantity and bar length to see the bar count.")
            self._draw_bars()
            return

        bar_length = bar * (12 if unit == "in" else 1000)
        res = hc.bars(tl, blade, qty, bar_length)
        bar_text = f"{trim_zeros(f'{bar:.4f}')} {self._bar_unit()}"
        big = f"{res.min_length / 12:,.2f} ft" if unit == "in" else f"{res.min_length / 1000:,.3f} m"
        length_lines = (
            f"({self._fmt_input(tl)} + {self._fmt_input(blade)}) × {count(qty)} = "
            f"{self._fmt_len(res.min_length)} {unit} min length\n"
            f"{self._fmt_len(res.min_length)} ÷ {trim_zeros(self._fmt_len(bar_length))} = "
            f"{res.bars_by_length:,.2f} bars by length")

        if not res.fits:
            blank(f"A {self._fmt_input(tl)} {unit} part plus the blade is longer than a {bar_text} bar. "
                  "Enter a longer bar length.")
            self.len_value.configure(text=f"{self._fmt_len(res.min_length)} {unit}")
            self.len_small.configure(text=big)
            self.ppb_value.configure(text="0")
            self.bars_math.configure(text=length_lines)
            self._draw_bars()
            return

        takes = "takes" if qty == 1 else "take"
        self._bars = (res, bar_text)
        self.bars_value.configure(text=count(res.bars))
        self.bars_unit.configure(text=f"× {bar_text}")
        self.len_value.configure(text=f"{self._fmt_len(res.min_length)} {unit}")
        self.len_small.configure(text=big)
        self.ppb_value.configure(text=count(res.parts_per_bar))
        if res.bars > res.bars_by_length_rounded:
            fit = "fits" if res.parts_per_bar == 1 else "fit"
            self.note.configure(text=(
                f"Length alone gives {plural(res.bars_by_length_rounded, 'bar')}, but only "
                f"{plural(res.parts_per_bar, 'whole part')} {fit} on a bar, so {plural(qty, 'part')} "
                f"{takes} {count(res.bars)}."))
            self.note_rule.grid()
            self.note.grid()
        else:
            self.note_rule.grid_remove()
            self.note.grid_remove()
        self.bars_math.configure(text=(
            f"{length_lines}\n{plural(res.parts_per_bar, 'whole part')} per bar, so {plural(qty, 'part')} "
            f"{takes} {plural(res.bars, 'bar')}"))
        self._draw_bars()

    def _style_toggle(self, button, on, quiet=False):
        if on:
            button.configure(fg_color=ACCENT, hover_color=ACCENT, text_color=ON_ACCENT, border_color=ACCENT)
        else:
            button.configure(fg_color=FIELD, hover_color=LINE, text_color=MUTED if quiet else INK,
                             border_color=LINE)

    def _render_chips(self):
        if self._chip_unit != self.unit:
            for button, _ in self.chip_buttons:
                button.destroy()
            self.chip_buttons = []
            sizes = INCH_SIZES if self.unit == "in" else MM_SIZES
            for i, value in enumerate(sizes):
                label = hc.fraction(value, 16) if self.unit == "in" else str(value)
                button = ctk.CTkButton(self.chips, text=label, width=50, height=30, corner_radius=4,
                                       border_width=1, font=self.font(14),
                                       command=lambda v=value: self._pick_size(v))
                button.grid(row=i // CHIPS_PER_ROW, column=i % CHIPS_PER_ROW, padx=(0, 6), pady=(0, 6))
                self.chip_buttons.append((button, value))
            self._chip_unit = self.unit
        current = hc.parse_number(self.vars["hex"].get())
        for button, value in self.chip_buttons:
            self._style_toggle(button, not math.isnan(current) and abs(current - value) < 1e-6)

    def _render_units(self):
        for name, label in self.unit_labels.items():
            if KIND[name] == "len":
                label.configure(text=self.unit)
            elif KIND[name] == "bar":
                label.configure(text=self._bar_unit())
        for unit, button in self.unit_buttons.items():
            self._style_toggle(button, unit == self.unit, quiet=True)
        self.next_caption.configure(text="Next 1/16 in up" if self.unit == "in" else "Next whole mm up")

    def _render_all(self):
        self._show_values(DEFAULTS)
        self._render_units()
        self._render_chips()
        self._render_stock()
        self._render_bars()

    # ------------------------------------------------------------------
    # Drawings
    # ------------------------------------------------------------------
    def _draw_stock(self):
        canvas = self.stock_canvas
        canvas.delete("all")
        if canvas.winfo_width() < 10 or canvas.winfo_height() < 10:
            return
        sk = Sketch(canvas, self._canvas_font)
        if self._stock is None:
            sk.message("Enter a hex size and a corner buffer to see the stock diameter.")
            return
        res, af_text, buf_text, has_buffer = self._stock
        cx, cy, radius = 176, 112, 88
        r_hex = radius * res.across_corners / res.min_dia
        half = r_hex * math.cos(math.pi / 6)
        corners = [(math.cos(math.radians(30 + 60 * i)), math.sin(math.radians(30 + 60 * i))) for i in range(6)]

        sk.hatch_ring(cx, cy, radius, r_hex)
        sk.polygon([(cx + r_hex * c, cy + r_hex * s) for c, s in corners], fill=PART, outline=SCRIBE, width=1.75)
        sk.circle(cx, cy, radius, outline=SCRIBE, width=1.75)
        sk.line([(cx - radius - 9, cy), (cx + radius + 9, cy)], CENTRE, 0.8, dash=(12, 3, 3, 3))
        sk.line([(cx, cy - radius - 9), (cx, cy + radius + 9)], CENTRE, 0.8, dash=(12, 3, 3, 3))

        # Corner buffer: amber between each corner and the bar.
        if has_buffer:
            for c, s in corners:
                sk.line([(cx + r_hex * c, cy + r_hex * s), (cx + radius * c, cy + radius * s)], ALLOW, 2)
            gy = cy - (radius + r_hex) / 2
            sk.circle(cx, gy, 2.2, fill=ALLOW)
            sk.line([(cx, gy), (cx - 34, 13), (cx - 46, 13)], ALLOW, 0.9)
            sk.text(cx - 50, 17.5, f"{buf_text} buffer", ALLOW, "e")

        # Across flats
        xl, xr, yd = cx - half, cx + half, 236
        sk.line([(xl, cy + r_hex / 2 + 5), (xl, yd + 5)], THIN)
        sk.line([(xr, cy + r_hex / 2 + 5), (xr, yd + 5)], THIN)
        sk.line([(xl, yd), (xr, yd)], THIN)
        sk.arrow(xl, yd, math.pi)
        sk.arrow(xr, yd, 0)
        sk.text_pair(cx, yd - 6, af_text, "across flats")

        # Stock diameter leader
        a = math.radians(38)
        px, py = cx + radius * math.cos(a), cy - radius * math.sin(a)
        qx, qy = cx + (radius + 26) * math.cos(a), cy - (radius + 26) * math.sin(a)
        sk.line([(px, py), (qx, qy), (qx + 10, qy)], THIN)
        sk.arrow(px, py, math.atan2(py - qy, px - qx))
        sk.text(qx + 14, qy + 4.5, f"Ø {self._fmt_dia(res.min_dia)}")

    def _draw_bars(self):
        canvas = self.bars_canvas
        canvas.delete("all")
        if canvas.winfo_width() < 10 or canvas.winfo_height() < 10:
            return
        sk = Sketch(canvas, self._canvas_font)
        if not isinstance(self._bars, tuple):
            sk.message(self._bars or "")
            return
        res, bar_text = self._bars
        unit = self.unit
        x0, x1, bar_h = 20, 340, 32
        scale = (x1 - x0) / res.bar_length

        rows = []
        if res.full_bars > 0:
            rows.append(("1 full bar" if res.full_bars == 1 else f"{count(res.full_bars)} full bars",
                         plural(res.parts_per_bar, "part") + (" each" if res.full_bars > 1 else ""),
                         res.parts_per_bar, res.drop_per_bar, True))
        if res.last_bar_parts < res.parts_per_bar:
            rows.append(("1 bar" if res.bars == 1 else "Last bar", plural(res.last_bar_parts, "part"),
                         res.last_bar_parts, res.last_bar_leftover, False))

        # Bar length across the top
        sk.line([(x0, 30), (x1, 30)], THIN)
        sk.line([(x0, 24), (x0, 36)], THIN)
        sk.line([(x1, 24), (x1, 36)], THIN)
        sk.arrow(x0, 30, math.pi)
        sk.arrow(x1, 30, 0)
        sk.text_pair(180, 23, bar_text, "bar")

        for i, (left, right, parts, rest, is_drop) in enumerate(rows):
            top = (122 if len(rows) == 1 else 76) + i * 96
            seg = res.per_part * scale
            kerf = res.blade * scale
            used = min(x1 - x0, parts * seg)
            sk.text(x0, top - 8, left)
            sk.text(x1, top - 8, right, SCRIBE_DIM, "e")
            sk.rect(x0, top, x0 + used, top + bar_h, fill=PART_FILL)
            if is_drop and rest * scale > 0.4:
                sk.hatch_rect(x0 + used, top, x1, top + bar_h)
            # Blade cuts, drawn while they are far enough apart to read
            if seg >= 2.2:
                width = max(kerf, min(1.2, seg / 6))
                for p in range(1, parts + 1):
                    x = x0 + p * seg - kerf / 2
                    if x > x1 + 0.01:
                        break
                    sk.line([(x, top), (x, top + bar_h)], ALLOW, width)
            sk.rect(x0, top, x1, top + bar_h, outline=SCRIBE, width=1.75)
            if rest * scale > 0.4:
                if is_drop:
                    sk.text(x1, top + bar_h + 17, f"{self._fmt_len(rest)} {unit} drop", ALLOW, "e")
                else:
                    sk.text(x1, top + bar_h + 17, f"{self._fmt_len(rest)} {unit} left over", SCRIBE_DIM, "e")


def main():
    # --self-test is for the build: start, check the default results, exit 0 if all is well.
    self_test = "--self-test" in sys.argv[1:]
    app = HexStockApp(check_updates=not self_test)
    failures = []
    if self_test:
        app.report_callback_exception = lambda *error: failures.append(error)

        def finish():
            shown = (app.dia_value.cget("text"), app.bars_value.cget("text"))
            if shown != ("0.9060", "2"):
                failures.append(shown)
            app.destroy()

        app.after(1500, finish)
    app.mainloop()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
