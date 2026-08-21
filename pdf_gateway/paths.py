"""Pfad-Hilfen und Settings-Verzeichnisstruktur.

Trennt PyInstaller-Resource-Auflösung (`resource_path`) sauber von den
Nutzer-Verzeichnissen unter Documents\\MA-PDF Gateway. Die Verzeichnisse
werden beim Import angelegt, damit alle weiteren Module darauf vertrauen
können.
"""
from __future__ import annotations

import os
import sys


def resource_path(relative_path: str) -> str:
    """Liefert einen Pfad zu einer mit-ausgelieferten Ressource.

    Funktioniert sowohl im Quellcode-Lauf als auch in einem PyInstaller-Build
    (dort liegen Ressourcen unter ``sys._MEIPASS``).
    """
    try:
        base_path = sys._MEIPASS  # type: ignore[attr-defined]
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)


BASE_PATH: str = resource_path("")
SETTINGS_DIR: str = os.path.join(os.path.expanduser("~"), "Documents", "MA-PDF Gateway")
SETTINGS_FILE: str = os.path.join(SETTINGS_DIR, "gateway_settings.json")
TEMP_DIR: str = os.path.join(SETTINGS_DIR, "Temp")
LOG_FILE: str = os.path.join(SETTINGS_DIR, "gateway.log")

os.makedirs(SETTINGS_DIR, exist_ok=True)
os.makedirs(TEMP_DIR, exist_ok=True)
