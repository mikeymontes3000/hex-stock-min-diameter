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
- The Windows app updates itself from GitHub Releases (see [Updates](#updates))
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

GitHub Actions runs both on every push (`.github/workflows/tests.yml`). The desktop tests include the updater (`desktop/test_updater.py`), with GitHub's replies and the downloads faked, so they need no network.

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

Then compile `HexMinDia.iss` with [Inno Setup 6](https://jrsoftware.org/isinfo.php) to make a Windows 11 installer. If an `app_icon.ico` sits next to the script it is used as the installer's icon.

## Updates

**Web app.** Publish it with GitHub Pages (repo Settings → Pages → Deploy from a branch → `main`). Everyone who opens the link then gets the newest version, with nothing to install.

**Windows app.** When it starts, the app asks GitHub whether a newer release exists. If one does, a bar at the top offers **Update now**:

1. It downloads the installer from this repository's release.
2. It checks the file against the size and SHA-256 that GitHub lists for it. A file that doesn't match is deleted, not run.
3. It starts the installer and closes. Windows asks for permission, as it does for any install.

If a release has no installer the app can verify, it only offers the download page. **Check for updates** at the bottom of the window runs the same check by hand.

Things to know:

- The check is one HTTPS request to GitHub's public API. GitHub sees the computer's IP address and the app's version; nothing else is sent. With no internet the check does nothing.
- Set the environment variable `HEXSTOCK_NO_UPDATE_CHECK=1` to turn the automatic check off.
- The installer is not code-signed, so Windows SmartScreen may warn about it. The checksum guards against a damaged or swapped download; it cannot guard against a release published from a compromised GitHub account.
- Version 1.0.0 has no updater. Install 1.1.0 or later once by hand to get it.

## Releasing a new version

1. Set the new version in `desktop/version.py` and in `desktop/HexMinDia.iss` (the tests fail if they differ).
2. Merge that to `main`.
3. In GitHub, open **Actions → Release → Run workflow** and run it on `main`. This works from a phone. It releases the version in `desktop/version.py` and creates the `v<version>` tag for you.

   Or, from a computer, push the tag yourself: `git tag v1.2.0` then `git push origin v1.2.0`. The tag must match the version.

A version can only be released once; to release again, set a higher version first.

The **Release** workflow (`.github/workflows/release.yml`) then builds the `.exe` and installer on Windows, runs the tests, starts the app, the `.exe` and the installed copy to check they work, and publishes a GitHub Release with the installer attached. Installed apps offer it the next time they start.

The build part is its own workflow (`.github/workflows/windows-build.yml`), which also runs on every push that changes `desktop/`, without publishing anything.

## License

MIT. The Barlow Semi Condensed font files in `fonts/` are licensed under the SIL Open Font License 1.1 (see [`fonts/OFL.txt`](fonts/OFL.txt)).
