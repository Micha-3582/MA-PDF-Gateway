"""MA-PDF Gateway — Entry-Point.

Diese Datei ist absichtlich schlank. Die eigentliche App liegt im
``pdf_gateway``-Paket. Hier passieren nur:

  1. Windows-DPI-Awareness aktivieren (muss VOR allen tkinter-Imports laufen)
  2. tkinterdnd2-Library-Pfad setzen, falls wir in einem PyInstaller-Build
     laufen (sys.frozen)
  3. Single-Instance-Check: zweiter Start beendet sich selbst und fokussiert
     das vorhandene Fenster.
  4. Crash-Handler installieren (Stack-Traces ins Log + Dialog)
  5. Hauptfenster instanziieren und Mainloop starten

Die Version wird aus ``pdf_gateway/__init__.py`` gelesen. Bei einer neuen
Version dort ändern – das build-Script greift automatisch darauf zu.
"""
from __future__ import annotations

import ctypes
import os
import sys

# --- 1) Schärfe / High-DPI Awareness für Windows ---
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

# --- 2) tkinterdnd2-Bibliothek im PyInstaller-Build wiederfinden ---
if getattr(sys, "frozen", False):
    base_path = sys._MEIPASS  # type: ignore[attr-defined]
    path_options = [
        os.path.join(base_path, "tkdnd", "win-x64"),
        os.path.join(base_path, "_internal", "tkdnd", "win-x64"),
    ]
    tk_lib = next((p for p in path_options if os.path.exists(p)), None)
    if tk_lib:
        os.environ["TKDND_LIBRARY"] = tk_lib
        os.environ["TCLLIBPATH"] = f'"{tk_lib.replace(chr(92), "/")}"'

# Importe erst NACH dem Setup-Code, damit DPI/tkdnd greifen.
from pdf_gateway import __version__  # noqa: E402
from pdf_gateway.crash_handler import install_crash_handler  # noqa: E402
from pdf_gateway.single_instance import acquire_lock, focus_existing_window  # noqa: E402


def main() -> int:
    # --- 3) Single-Instance-Check ---
    ok, other_pid = acquire_lock()
    if not ok:
        focus_existing_window()
        return 0

    # --- 4) Crash-Handler vor App-Start installieren ---
    # (Root noch nicht da -> erstmal ohne; nach Tk-Init reichen wir's nach)
    install_crash_handler(root=None)

    # --- 5) App starten ---
    from pdf_gateway.app import PaperlessNextGen
    app = PaperlessNextGen()
    # Tk-Root vorhanden -> Crash-Handler erneut binden, damit auch
    # Tk-Callback-Exceptions und Worker-Threads den Dialog auslösen.
    install_crash_handler(root=app)
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
