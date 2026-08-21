"""Kleine, zustandsfreie Helfer ohne UI- oder PDF-Abhängigkeiten."""
from __future__ import annotations

import re
import tkinter as tk


def fix_date_format(text: str) -> str:
    """Wandelt DE-Datumsschreibweisen (TT.MM.JJJJ, TT-MM-JJJJ) nach
    ISO-Format (JJJJ-MM-TT) um. Lässt andere Eingaben unverändert.
    """
    match = re.search(r"(\d{2})[.-](\d{2})[.-](\d{4})", str(text))
    if match:
        d, m, y = match.groups()
        return f"{y}-{m}-{d}"
    return text


def sanitize_filename(text: str) -> str:
    """Macht einen Eingabe-String dateinamensicher.

    Ersetzt Umlaute, entfernt Sonderzeichen und behält nur ASCII-Letter,
    Ziffern, Bindestrich, Unterstrich und Punkt. Leere/None-Eingaben werden
    auf ``Unbenannt`` gemappt.
    """
    text = str(text)
    if not text or text.lower() == "none":
        return "Unbenannt"

    replacements = {
        "ä": "ae", "ö": "oe", "ü": "ue",
        "Ä": "AE", "Ö": "OE", "Ü": "UE",
        "ß": "ss",
    }
    for char, rep in replacements.items():
        text = text.replace(char, rep)

    text = text.replace("--- Kategorie wählen ---", "Unbekannt").replace("None", "")
    return re.sub(r"[^a-zA-Z0-9_\-.]", "", text.replace(" ", "-")).strip("-")


def center_window_on_screen(window: tk.Misc, taskbar_padding: int = 60) -> None:
    """Zentriert ein Tk-Fenster auf dem primären Bildschirm.

    Berücksichtigt eine Taskleisten-Reserve am unteren Rand (Default 60 px).
    Ist das Fenster höher als die so berechnete Workarea, wird die Höhe
    geclampt – sonst verschwindet der untere Teil hinter der Taskleiste und
    der Nutzer kommt nicht mehr an die unten liegenden Buttons.
    """
    window.update_idletasks()
    screen_w = window.winfo_screenwidth()
    screen_h = window.winfo_screenheight()
    workarea_h = max(200, screen_h - taskbar_padding)

    win_w = window.winfo_width()
    win_h = window.winfo_height()

    if win_h > workarea_h:
        win_h = workarea_h
    if win_w > screen_w:
        win_w = screen_w

    x = max(0, (screen_w - win_w) // 2)
    y = max(0, (workarea_h - win_h) // 2)
    window.geometry(f"{win_w}x{win_h}+{x}+{y}")


def center_window(window: tk.Misc, parent: tk.Misc) -> None:
    """Zentriert ``window`` über ``parent``."""
    window.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() // 2) - (window.winfo_width() // 2)
    y = parent.winfo_rooty() + (parent.winfo_height() // 2) - (window.winfo_height() // 2)
    window.geometry(f"+{x}+{y}")
