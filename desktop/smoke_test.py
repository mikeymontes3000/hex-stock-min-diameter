"""
Starts the real app window, checks what it shows, and saves screenshots.

The build runs this on Windows so every release is known to start and calculate there:
    python smoke_test.py [folder for screenshots]

It needs Pillow for the screenshots (pip install pillow). It makes no network requests.
Exit code 0 means every check passed.
"""

import os
import sys

from PIL import ImageGrab

import hex_min_diameter as app_module
import updater
from version import __version__


def main() -> int:
    folder = sys.argv[1] if len(sys.argv) > 1 else "."
    os.makedirs(folder, exist_ok=True)
    failures = []
    app = app_module.HexStockApp(check_updates=False)
    app.report_callback_exception = lambda *error: failures.append(f"error in the app: {error[1]!r}")
    app.attributes("-topmost", True)   # keep other windows out of the screenshots

    def settle():
        for _ in range(8):
            app.update_idletasks()
            app.update()

    def expect(what, actual, wanted):
        if actual != wanted:
            failures.append(f"{what}: got {actual!r}, wanted {wanted!r}")

    def shot(name):
        settle()
        ImageGrab.grab().save(os.path.join(folder, name))

    def text(widget):
        return widget.cget("text")

    def run():
        try:
            print("font family:", app.family)
            print("window:", app.winfo_width(), "x", app.winfo_height(),
                  "screen:", app.winfo_screenwidth(), "x", app.winfo_screenheight())

            settle()
            expect("default min diameter", text(app.dia_value), "0.9060")
            expect("default next size", text(app.next_value), "15/16 in")
            expect("default bars", (text(app.bars_value), text(app.bars_unit)), ("2", "× 12 ft"))
            expect("default min length", (text(app.len_value), text(app.len_small)), ("262.500 in", "21.88 ft"))
            expect("default parts per bar", text(app.ppb_value), "54")
            shot("1-default.png")

            app.vars["hex"].set("1-1/8")
            app.vars["tl"].set("50")
            app.vars["qty"].set("5")
            settle()
            expect("1-1/8 hex", text(app.dia_value), "1.3390")
            expect("long parts", text(app.bars_value), "3")
            expect("long parts note shown", bool(app.note.winfo_manager()), True)

            app.vars["hex"].set("1,250")
            settle()
            expect("comma message", text(app.errors["hex"]), "Use a decimal point, without commas")
            shot("2-note-and-error.png")

            app._reset("stock")
            app._reset("bars")
            app._set_unit("mm")
            settle()
            expect("metric min diameter", (text(app.dia_value), text(app.dia_unit)), ("23.013", "mm"))
            app._set_unit("in")
            settle()
            expect("round trip", {k: v.get() for k, v in app.vars.items()}, app_module.DEFAULTS)

            # The update bar, shown the way the installed app shows it, without touching the network.
            app._can_self_install = True
            app._show_update(updater.Update(
                version="9.9.9", page_url=updater.RELEASES_PAGE,
                installer_url=updater.DOWNLOAD_PREFIX + "v9.9.9/HexMinDia_Setup_v9.9.9.exe",
                size=1, sha256="0" * 64))
            settle()
            expect("update bar shown", bool(app.update_bar.winfo_manager()), True)
            expect("update bar text", text(app.update_text), f"Version 9.9.9 is available. You have {__version__}.")
            expect("update button", text(app.update_primary), "Update now")
            shot("3-update-available.png")

            app.theme_switch.toggle()
            shot("4-dark.png")
        except Exception as error:   # report it instead of leaving the window open
            failures.append(f"smoke test crashed: {error!r}")
        finally:
            app.destroy()

    app.after(1500, run)
    app.mainloop()
    for failure in failures:
        print("FAILED:", failure)
    print("smoke test:", "FAILED" if failures else "passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
