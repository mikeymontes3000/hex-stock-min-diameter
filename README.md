# Hex Stock Min Diameter Calculator

Two shop calculators on one page:

- **Stock diameter** – the minimum round stock diameter needed to machine a hexagon of a given flat-to-flat (AF) size, with a configurable corner buffer.
- **Bar quantity** – how many bars a run of parts needs, from the part total length (T/L), blade thickness, quantity and bar length.

**Public repo:** [https://github.com/mikeymontes3000/hex-stock-min-diameter](https://github.com/mikeymontes3000/hex-stock-min-diameter)

## Math

### Stock diameter

```
Across corners = AF × 2/√3          (AF × 1.1547)
Min Diameter   = Across corners + 2 × buffer
```

Example: **0.750 in AF + 0.020 in buffer → 0.9060 in** min diameter (next 1/16 in up: 15/16).

### Bar quantity

```
Min length required = (T/L + blade thickness) × qty
Bars by length      = Min length required ÷ bar length
Parts per bar       = whole (T/L + blade thickness) lengths that fit in one bar
Bars required       = qty ÷ parts per bar, rounded up
```

Example: **2.500 in parts, 0.125 in blade, 100 pcs, 12 ft bars → 262.500 in** min length (1.82 bars by length), 54 parts per bar, **2 bars**.

Bars are counted in whole parts, so the count is never short when parts are long. Five 50 in parts are 1.74 bars by length, but only two fit on a 12 ft bar, so the job takes 3 bars. The page says so when the two counts differ.

## Features

- Live calculation as you type (no button)
- Inch / mm toggle that converts the current values (bar length switches between ft and m)
- Dimensioned drawing of the hex inside the round stock, with the buffer called out
- Cut layout drawing for the bar quantity: parts per bar, drop, and what is left on the last bar
- One-tap common hex sizes; fractions such as `3/4` or `1-1/8` can also be typed
- Editable corner buffer (default 0.020 in), blade thickness (default 0.125 in) and bar length (default 12 ft)
- Shows the arithmetic behind each result
- Light / dark theme that follows the system setting, with a manual switch
- Remembers units, theme and the last values on the device (web app)
- No network requests: the web app's font is bundled in `fonts/`

## Web app

Open [`index.html`](index.html) in a browser. No build step. Keep the `fonts/` folder next to it.

Or serve locally:

```bash
python3 -m http.server 8080
```

## Tests

The arithmetic is checked against the same hand-worked cases in both apps:

```bash
node --test                               # web app (index.html)
python -m unittest discover -s desktop    # desktop app (desktop/hexcalc.py)
```

GitHub Actions runs both on every push (`.github/workflows/tests.yml`).

## Windows desktop app

The same two calculators and drawings as the web app. It uses Bahnschrift, the DIN-style font that ships with Windows 10 and 11.

```bash
cd desktop
pip install customtkinter
python hex_min_diameter.py
```

Build an `.exe` (from Command Prompt, not PowerShell `^` line-continuations):

```bash
python -m pip install customtkinter pyinstaller
python -m PyInstaller --onefile --windowed --name HexMinDia --collect-all customtkinter hex_min_diameter.py
```

Then compile `HexMinDia.iss` with [Inno Setup 6](https://jrsoftware.org/isinfo.php) to make a Windows 11 installer.

## License

MIT. The Barlow Semi Condensed font files in `fonts/` are licensed under the SIL Open Font License 1.1 (see [`fonts/OFL.txt`](fonts/OFL.txt)).
