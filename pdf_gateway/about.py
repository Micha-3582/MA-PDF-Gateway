"""Über-Dialog (F1).

Zeigt App-Name, Version, Copyright und schnelle Links auf Webseite,
Log-Datei und Settings-Verzeichnis. Bewusst minimalistisch – die
Information soll erkennbar sein, kein Marketing-Block.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tkinter as tk
import webbrowser
from datetime import datetime

from . import __version__
from .logging_setup import logger
from .paths import LOG_FILE, SETTINGS_DIR, resource_path
from .util import center_window_on_screen
from .widgets import apply_icon


WEBSITE_URL = "https://ma-multiservice.de"
SOURCE_URL = "https://github.com/Micha-3582/MA-PDF-Gateway"


def _open_path(path: str) -> None:
    """Öffnet eine Datei oder einen Ordner mit dem System-Standardprogramm."""
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception:
        logger.exception("Pfad konnte nicht geöffnet werden: %s", path)


def _build_date_str() -> str:
    """Liefert das mtime-Datum der eigenen Binary/Datei – als Build-Datum."""
    try:
        if getattr(sys, "frozen", False):
            target = sys.executable
        else:
            # Verwende __init__.py des Pakets als Quell-Datum
            from . import __file__ as pkg_file
            target = pkg_file
        ts = os.path.getmtime(target)
        return datetime.fromtimestamp(ts).strftime("%d.%m.%Y")
    except Exception:
        return "—"


def show_about(parent: tk.Misc) -> None:
    """Öffnet den Über-Dialog modal über ``parent``."""
    win = tk.Toplevel(parent)
    win.title("Über MA-PDF Gateway")
    win.resizable(True, True)
    win.minsize(380, 300)
    win.configure(bg="white")
    win.transient(parent)
    win.grab_set()
    apply_icon(win)

    main_f = tk.Frame(win, bg="white", padx=25, pady=25)
    main_f.pack(expand=True, fill="both")

    # App-Icon
    icon_path = resource_path("icon.ico")
    if os.path.exists(icon_path):
        try:
            from PIL import Image, ImageTk
            img = Image.open(icon_path)
            img.thumbnail((64, 64))
            tk_img = ImageTk.PhotoImage(img)
            lbl_icon = tk.Label(main_f, image=tk_img, bg="white")
            lbl_icon.image = tk_img  # type: ignore[attr-defined]  Referenz halten
            lbl_icon.pack()
        except Exception:
            logger.debug("Icon konnte im About-Dialog nicht geladen werden", exc_info=True)

    tk.Label(
        main_f, text="MA-PDF Gateway",
        font=("Segoe UI", 16, "bold"), bg="white",
    ).pack(pady=(8, 0))

    tk.Label(
        main_f, text=f"Version {__version__}",
        font=("Segoe UI", 10), bg="white", fg="#333",
    ).pack()

    tk.Label(
        main_f, text=f"Build: {_build_date_str()}",
        font=("Segoe UI", 9), bg="white", fg="#666",
    ).pack(pady=(0, 12))

    tk.Label(
        main_f,
        text=(
            "Drag&Drop-Frontend für Paperless-ngx mit Bild-Optimierung,\n"
            "KI-Klassifizierung und PDF-Vorverarbeitung."
        ),
        font=("Segoe UI", 9), bg="white", fg="#555", justify="center",
    ).pack(pady=(0, 15))

    tk.Label(
        main_f, text="© MA-Multiservice.de",
        font=("Segoe UI", 9, "italic"), bg="white", fg="#888",
    ).pack()

    lbl_source = tk.Label(
        main_f, text="Freie Software (AGPL-3.0), ohne Gewährleistung – Quellcode ansehen",
        font=("Segoe UI", 8, "underline"), bg="white", fg="#0078d7", cursor="hand2",
    )
    lbl_source.pack(pady=(4, 0))
    lbl_source.bind("<Button-1>", lambda _e: webbrowser.open(SOURCE_URL))

    # Action-Buttons
    btn_row = tk.Frame(main_f, bg="white")
    btn_row.pack(side="bottom", pady=(15, 0))

    def _open_log() -> None:
        if os.path.exists(LOG_FILE):
            _open_path(LOG_FILE)
        else:
            _open_path(SETTINGS_DIR)

    def _open_settings_dir() -> None:
        _open_path(SETTINGS_DIR)

    def _open_website() -> None:
        webbrowser.open(WEBSITE_URL)

    style_btn = dict(
        font=("Segoe UI", 9, "bold"), bd=0, relief="flat",
        cursor="hand2", pady=4, padx=10,
    )

    tk.Button(
        btn_row, text="🌐 Webseite", command=_open_website,
        bg="#0078d7", fg="white",
        activebackground="#005a9e", activeforeground="white",
        **style_btn,
    ).pack(side="left", padx=4)

    tk.Button(
        btn_row, text="📂 Daten-Ordner", command=_open_settings_dir,
        bg="#6c757d", fg="white",
        activebackground="#5a6268", activeforeground="white",
        **style_btn,
    ).pack(side="left", padx=4)

    tk.Button(
        btn_row, text="📄 Log öffnen", command=_open_log,
        bg="#6c757d", fg="white",
        activebackground="#5a6268", activeforeground="white",
        **style_btn,
    ).pack(side="left", padx=4)

    tk.Button(
        btn_row, text="Schließen", command=win.destroy,
        bg="#e2e6ea", fg="#333",
        activebackground="#dae0e5", activeforeground="#333",
        **style_btn,
    ).pack(side="left", padx=4)

    win.bind("<Escape>", lambda _e: win.destroy())
    win.bind("<Return>", lambda _e: win.destroy())
    center_window_on_screen(win)
