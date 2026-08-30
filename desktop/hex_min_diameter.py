#!/usr/bin/env python3
"""
Hex Stock Minimum Diameter Calculator
=====================================
Calculates the minimum round bar / stock diameter required to machine a hex
of a given flat-to-flat (AF) size while maintaining a specified radial buffer
between the hex corners and the outer circle.

Math:
    R = AF / √3          (circumradius of the hex)
    Min Radius = R + buffer
    Min Diameter = 2 × (R + buffer)

Default buffer = 0.020 in (editable)
Live calculation – no button needed.
Supports Inch / mm with live conversion.
Dark / Light mode.
Includes optional AI-generated industrial futuristic header image
and a live geometry visualizer.

To run (developer):
    pip install customtkinter pillow
    python hex_min_diameter.py

To create Windows .exe + professional installer (see README.md for full steps):
    1. pyinstaller --onefile --windowed --name HexMinDia --icon app_icon.ico
           --add-data "header.jpg;." --add-data "fitting.jpg;." --collect-all customtkinter
           hex_min_diameter.py
    2. Compile HexMinDia.iss with Inno Setup → HexMinDia_Setup.exe
"""

import customtkinter as ctk
import math
import os
import sys
from tkinter import Canvas

# Optional Pillow for images
try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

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

# -----------------------------------------------------------------------------
# Appearance defaults
# -----------------------------------------------------------------------------
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("dark-blue")


def resource_path(relative_path: str) -> str:
    """
    Get absolute path to resource.
    Works for:
      - Running as .py script
      - PyInstaller --onefile (sys._MEIPASS temp folder)
      - Installed / --onedir (next to the .exe)
    """
    candidates = []

    # 1. PyInstaller onefile temporary extraction folder
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidates.append(os.path.join(sys._MEIPASS, relative_path))

    # 2. Directory of the executable (installed or onedir)
    if getattr(sys, "frozen", False):
        candidates.append(os.path.join(os.path.dirname(sys.executable), relative_path))

    # 3. Directory of this script (development)
    try:
        candidates.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), relative_path))
    except Exception:
        pass

    # 4. Current working directory fallback
    candidates.append(os.path.join(os.path.abspath("."), relative_path))

    for path in candidates:
        if os.path.exists(path):
            return path

    # Return first candidate even if missing (caller will handle)
    return candidates[0] if candidates else relative_path


class HexMinDiameterApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Hex Stock Min Diameter Calculator")
        self.geometry("780x780")
        self.minsize(640, 700)

        # Internal unit tracking ("in" or "mm")
        self.current_unit = "in"
        self.IN_TO_MM = 25.4

        # Build UI
        self._build_ui()
        self.update_calculations()

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)  # results + viz grow

        # ---- Header image (optional) ----
        self.header_label = None
        if HAS_PIL:
            for candidate in ("header.jpg", "header.png", "header_banner.jpg"):
                path = resource_path(candidate)
                if os.path.exists(path):
                    try:
                        img = Image.open(path)
                        # Resize to nice banner width while keeping aspect
                        target_w = 740
                        ratio = target_w / img.width
                        target_h = max(90, int(img.height * ratio))
                        img = img.resize((target_w, target_h), Image.Resampling.LANCZOS)
                        ctk_img = ctk.CTkImage(light_image=img, dark_image=img,
                                               size=(target_w, target_h))
                        self.header_label = ctk.CTkLabel(self, image=ctk_img, text="")
                        self.header_label.grid(row=0, column=0, sticky="ew", padx=15, pady=(12, 4))
                        break
                    except Exception:
                        pass

        # ---- Title row ----
        title_frame = ctk.CTkFrame(self, fg_color="transparent")
        title_frame.grid(row=1, column=0, sticky="ew", padx=20, pady=(8 if self.header_label else 15, 4))
        title_frame.grid_columnconfigure(0, weight=1)

        title = ctk.CTkLabel(
            title_frame,
            text="⬡  HEX STOCK  →  MIN DIAMETER",
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold"),
            text_color="#00d4ff"
        )
        title.grid(row=0, column=0, sticky="w")

        # Dark mode switch
        self.theme_switch = ctk.CTkSwitch(
            title_frame, text="Dark Mode",
            command=self._toggle_theme, onvalue=1, offvalue=0
        )
        self.theme_switch.select()
        self.theme_switch.grid(row=0, column=1, sticky="e", padx=(10, 0))

        # Subtitle
        subtitle = ctk.CTkLabel(
            self,
            text="Minimum round stock diameter to machine a hex with corner buffer",
            font=ctk.CTkFont(size=12),
            text_color="#9aa0a6"
        )
        subtitle.grid(row=2, column=0, sticky="w", padx=22, pady=(0, 8))

        # ---- Main content (inputs | results) ----
        content = ctk.CTkFrame(self, fg_color="transparent")
        content.grid(row=3, column=0, sticky="nsew", padx=15, pady=5)
        content.grid_columnconfigure(0, weight=1)
        content.grid_columnconfigure(1, weight=1)
        content.grid_rowconfigure(1, weight=1)

        # ========== LEFT: INPUTS ==========
        left = ctk.CTkFrame(content, corner_radius=12)
        left.grid(row=0, column=0, rowspan=2, sticky="nsew", padx=(0, 8), pady=0)
        left.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(left, text="INPUTS", font=ctk.CTkFont(size=13, weight="bold"),
                     text_color="#00d4ff").grid(row=0, column=0, sticky="w", padx=18, pady=(14, 8))

        # Units segmented control
        unit_row = ctk.CTkFrame(left, fg_color="transparent")
        unit_row.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 10))
        ctk.CTkLabel(unit_row, text="Units", font=ctk.CTkFont(size=12)).pack(side="left")
        self.unit_var = ctk.StringVar(value="Inch")
        self.unit_seg = ctk.CTkSegmentedButton(
            unit_row, values=["Inch", "mm"],
            variable=self.unit_var, command=self._on_unit_change,
            width=140
        )
        self.unit_seg.pack(side="right")

        # Hex AF
        ctk.CTkLabel(left, text="Hex Size  (Flat-to-Flat / AF)",
                     font=ctk.CTkFont(size=13)).grid(row=2, column=0, sticky="w", padx=18, pady=(8, 0))
        hex_entry_row = ctk.CTkFrame(left, fg_color="transparent")
        hex_entry_row.grid(row=3, column=0, sticky="ew", padx=18, pady=4)
        self.hex_var = ctk.StringVar(value="0.750")
        self.hex_entry = ctk.CTkEntry(
            hex_entry_row, textvariable=self.hex_var, width=160, height=36,
            font=ctk.CTkFont(size=16), justify="right"
        )
        self.hex_entry.pack(side="left")
        self.hex_unit_lbl = ctk.CTkLabel(hex_entry_row, text="in", width=36)
        self.hex_unit_lbl.pack(side="left", padx=(6, 0))
        self.hex_var.trace_add("write", lambda *_: self.update_calculations())

        # Buffer
        ctk.CTkLabel(left, text="Corner Buffer  (min clearance)",
                     font=ctk.CTkFont(size=13)).grid(row=4, column=0, sticky="w", padx=18, pady=(14, 0))
        buf_entry_row = ctk.CTkFrame(left, fg_color="transparent")
        buf_entry_row.grid(row=5, column=0, sticky="ew", padx=18, pady=4)
        self.buffer_var = ctk.StringVar(value="0.020")
        self.buffer_entry = ctk.CTkEntry(
            buf_entry_row, textvariable=self.buffer_var, width=160, height=36,
            font=ctk.CTkFont(size=16), justify="right"
        )
        self.buffer_entry.pack(side="left")
        self.buffer_unit_lbl = ctk.CTkLabel(buf_entry_row, text="in", width=36)
        self.buffer_unit_lbl.pack(side="left", padx=(6, 0))
        self.buffer_var.trace_add("write", lambda *_: self.update_calculations())

        # Formula
        formula_frame = ctk.CTkFrame(left, fg_color=("#2a2a2a", "#1e1e1e"), corner_radius=8)
        formula_frame.grid(row=6, column=0, sticky="ew", padx=14, pady=(18, 8))
        ctk.CTkLabel(
            formula_frame,
            text="R = AF  /  √3\nMin Dia = 2 × (R + buffer)",
            font=ctk.CTkFont(size=12),
            text_color="#aaaaaa",
            justify="left"
        ).pack(padx=12, pady=10, anchor="w")

        # Optional side image
        if HAS_PIL:
            fit_path = resource_path("fitting.jpg")
            if os.path.exists(fit_path):
                try:
                    img = Image.open(fit_path)
                    img = img.resize((220, 148), Image.Resampling.LANCZOS)
                    ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=(220, 148))
                    img_lbl = ctk.CTkLabel(left, image=ctk_img, text="")
                    img_lbl.grid(row=7, column=0, padx=14, pady=(4, 14))
                except Exception:
                    pass

        # ========== RIGHT: RESULTS ==========
        right = ctk.CTkFrame(content, corner_radius=12)
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0), pady=0)
        right.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(right, text="RESULTS", font=ctk.CTkFont(size=13, weight="bold"),
                     text_color="#00d4ff").grid(row=0, column=0, sticky="w", padx=18, pady=(14, 10))

        self.r_label = ctk.CTkLabel(right, text="Hex Circumradius (R):  —",
                                    font=ctk.CTkFont(size=14))
        self.r_label.grid(row=1, column=0, sticky="w", padx=18, pady=3)

        self.buffered_r_label = ctk.CTkLabel(right, text="Buffered Radius:  —",
                                             font=ctk.CTkFont(size=14))
        self.buffered_r_label.grid(row=2, column=0, sticky="w", padx=18, pady=3)

        # Big result
        self.dia_label = ctk.CTkLabel(
            right, text="MIN DIAMETER\n—",
            font=ctk.CTkFont(size=26, weight="bold"),
            text_color="#00ff9f",
            justify="center"
        )
        self.dia_label.grid(row=3, column=0, sticky="ew", padx=18, pady=(16, 8))

        # Example reminder
        example = ctk.CTkLabel(
            right,
            text="Example: 0.750 AF + 0.020 buffer → ≈ 0.906 Ø",
            font=ctk.CTkFont(size=11),
            text_color="#777777"
        )
        example.grid(row=4, column=0, sticky="w", padx=18, pady=(0, 12))

        # ========== VISUALIZER (full width under results) ==========
        viz_container = ctk.CTkFrame(content, corner_radius=12)
        viz_container.grid(row=1, column=1, sticky="nsew", padx=(8, 0), pady=(10, 0))
        viz_container.grid_columnconfigure(0, weight=1)
        viz_container.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            viz_container,
            text="GEOMETRY PREVIEW  (schematic – relative scale)",
            font=ctk.CTkFont(size=11),
            text_color="#9aa0a6"
        ).grid(row=0, column=0, sticky="w", padx=12, pady=(8, 2))

        self.canvas = Canvas(viz_container, bg="#121212", highlightthickness=0, height=240)
        self.canvas.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))

        # ---- Footer ----
        footer = ctk.CTkLabel(
            self,
            text="Live calculation  •  CustomTkinter  •  To make .exe:  pyinstaller --onefile --windowed --name HexMinDia hex_min_diameter.py\n"
                 "AI images included (header + fittings).  Generate more with: “round hydraulic fittings seen through a jet flying night sky industrial futuristic”",
            font=ctk.CTkFont(size=10),
            text_color="#555555",
            justify="center"
        )
        footer.grid(row=4, column=0, pady=(6, 10), padx=15)

        # Redraw on resize
        self.canvas.bind("<Configure>", lambda e: self.after(30, self._draw_geometry))

    # ------------------------------------------------------------------
    # Theme
    # ------------------------------------------------------------------
    def _toggle_theme(self):
        if self.theme_switch.get():
            ctk.set_appearance_mode("Dark")
            self.canvas.configure(bg="#121212")
        else:
            ctk.set_appearance_mode("Light")
            self.canvas.configure(bg="#e8e8e8")
        self.update_calculations()

    # ------------------------------------------------------------------
    # Unit conversion
    # ------------------------------------------------------------------
    def _on_unit_change(self, value: str):
        try:
            hex_val = float(self.hex_var.get() or 0)
            buf_val = float(self.buffer_var.get() or 0)
        except ValueError:
            hex_val = 0.0
            buf_val = 0.0

        if value == "mm" and self.current_unit == "in":
            self.hex_var.set(f"{hex_val * self.IN_TO_MM:.3f}")
            self.buffer_var.set(f"{buf_val * self.IN_TO_MM:.3f}")
            self.hex_unit_lbl.configure(text="mm")
            self.buffer_unit_lbl.configure(text="mm")
            self.current_unit = "mm"
        elif value == "Inch" and self.current_unit == "mm":
            self.hex_var.set(f"{hex_val / self.IN_TO_MM:.4f}")
            self.buffer_var.set(f"{buf_val / self.IN_TO_MM:.4f}")
            self.hex_unit_lbl.configure(text="in")
            self.buffer_unit_lbl.configure(text="in")
            self.current_unit = "in"

        self.update_calculations()

    # ------------------------------------------------------------------
    # Calculation + display
    # ------------------------------------------------------------------
    def update_calculations(self, *args):
        try:
            hex_str = self.hex_var.get().strip()
            buf_str = self.buffer_var.get().strip()
            if not hex_str or not buf_str:
                raise ValueError("empty")

            hex_val = float(hex_str)
            buf_val = float(buf_str)
            if hex_val <= 0 or buf_val < 0:
                raise ValueError("non-positive")

            # Convert inputs to inches for internal math
            if self.current_unit == "mm":
                hex_in = hex_val / self.IN_TO_MM
                buf_in = buf_val / self.IN_TO_MM
            else:
                hex_in = hex_val
                buf_in = buf_val

            R = hex_in / math.sqrt(3)
            buffered_R = R + buf_in
            min_dia = 2.0 * buffered_R

            # Convert results back to display unit
            if self.current_unit == "mm":
                R_disp = R * self.IN_TO_MM
                bufR_disp = buffered_R * self.IN_TO_MM
                dia_disp = min_dia * self.IN_TO_MM
                unit = "mm"
                fmt = ".3f"
            else:
                R_disp = R
                bufR_disp = buffered_R
                dia_disp = min_dia
                unit = "in"
                fmt = ".4f"

            self.r_label.configure(text=f"Hex Circumradius (R):  {R_disp:{fmt}} {unit}")
            self.buffered_r_label.configure(text=f"Buffered Radius:  {bufR_disp:{fmt}} {unit}")
            self.dia_label.configure(text=f"MIN DIAMETER\n{dia_disp:{fmt}} {unit}")

            # Store for visualizer (always inches)
            self._last_R = R
            self._last_buffered_R = buffered_R
            self._draw_geometry()

        except (ValueError, ZeroDivisionError):
            self.r_label.configure(text="Hex Circumradius (R):  —")
            self.buffered_r_label.configure(text="Buffered Radius:  —")
            self.dia_label.configure(text="MIN DIAMETER\n—")
            self._last_R = None
            self._last_buffered_R = None
            self.canvas.delete("all")

    # ------------------------------------------------------------------
    # Geometry visualizer
    # ------------------------------------------------------------------
    def _draw_geometry(self):
        self.canvas.delete("all")
        w = self.canvas.winfo_width()
        h = self.canvas.winfo_height()
        if w < 10 or h < 10:
            return

        cx, cy = w // 2, h // 2

        if not hasattr(self, "_last_R") or self._last_R is None or self._last_R <= 0:
            self.canvas.create_text(cx, cy, text="Enter a valid positive hex size",
                                    fill="#666666", font=("Segoe UI", 11))
            return

        R = self._last_R
        buffered_R = self._last_buffered_R
        max_r = max(buffered_R, 1e-9)
        scale = min(w, h) * 0.40 / max_r

        is_dark = ctk.get_appearance_mode() == "Dark"
        col_outer = "#00d4ff" if is_dark else "#0077aa"
        col_hex = "#ff6b35" if is_dark else "#d35400"
        col_buf = "#2ecc71" if is_dark else "#27ae60"
        col_text = "#bbbbbb" if is_dark else "#333333"
        col_inner = "#555555" if is_dark else "#999999"

        r_outer = buffered_R * scale
        r_hex = R * scale

        # Outer stock circle
        self.canvas.create_oval(cx - r_outer, cy - r_outer,
                                cx + r_outer, cy + r_outer,
                                outline=col_outer, width=2)

        # Thin circle at pure hex circumradius
        self.canvas.create_oval(cx - r_hex, cy - r_hex,
                                cx + r_hex, cy + r_hex,
                                outline=col_inner, width=1, dash=(3, 3))

        # Flat-top hexagon (AF is vertical distance between flats)
        points = []
        for i in range(6):
            angle = math.radians(30 + i * 60)  # flat-top orientation
            x = cx + r_hex * math.cos(angle)
            y = cy + r_hex * math.sin(angle)
            points.extend([x, y])
        self.canvas.create_polygon(points, outline=col_hex, fill="", width=2)

        # Buffer radial ticks at the six vertices
        for i in range(6):
            angle = math.radians(30 + i * 60)
            x1 = cx + r_hex * math.cos(angle)
            y1 = cy + r_hex * math.sin(angle)
            x2 = cx + r_outer * math.cos(angle)
            y2 = cy + r_outer * math.sin(angle)
            self.canvas.create_line(x1, y1, x2, y2, fill=col_buf, width=1, dash=(2, 2))

        # Center mark
        self.canvas.create_line(cx - 6, cy, cx + 6, cy, fill=col_text)
        self.canvas.create_line(cx, cy - 6, cx, cy + 6, fill=col_text)

        # Legend
        self.canvas.create_text(10, 12, anchor="nw",
                                text="● Cyan  =  min stock diameter",
                                fill=col_outer, font=("Segoe UI", 9))
        self.canvas.create_text(10, 28, anchor="nw",
                                text="● Orange = hex (flat-to-flat)",
                                fill=col_hex, font=("Segoe UI", 9))
        self.canvas.create_text(10, 44, anchor="nw",
                                text="● Green  = buffer gap",
                                fill=col_buf, font=("Segoe UI", 9))


if __name__ == "__main__":
    app = HexMinDiameterApp()
    app.mainloop()
