# Hex Stock Min Diameter Calculator

Live calculator for the **minimum round stock diameter** needed to machine a hexagon of a given flat-to-flat (AF) size, with a configurable corner buffer.

**Public repo:** [https://github.com/mikeymontes3000/hex-stock-min-diameter](https://github.com/mikeymontes3000/hex-stock-min-diameter)

## Math

```
R            = AF / √3
Min Radius   = R + buffer
Min Diameter = 2 × (R + buffer)
```

Example: **0.750 in AF + 0.020 in buffer → 0.9060 in** min diameter.

## Features

- Live calculation as you type (no button)
- Inch / mm toggle with conversion of current values
- Editable corner buffer (default 0.020 in)
- Dark / light mode
- Geometry preview of hex, circumradius, outer stock circle, and buffer gaps

## Web app

Open [`index.html`](index.html) in a browser. No build step.

Or serve locally:

```bash
python3 -m http.server 8080
```

## Windows desktop app

```bash
cd desktop
pip install customtkinter pillow
python hex_min_diameter.py
```

Build an `.exe` (from Command Prompt, not PowerShell `^` line-continuations):

```bash
python -m pip install customtkinter pillow pyinstaller
python -m PyInstaller --onefile --windowed --name HexMinDia --collect-all customtkinter hex_min_diameter.py
```

Then compile `HexMinDia.iss` with [Inno Setup 6](https://jrsoftware.org/isinfo.php) to make a Windows 11 installer.

## License

MIT
