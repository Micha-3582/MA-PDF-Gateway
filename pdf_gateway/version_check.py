"""Online-Update-Check.

Lädt von einer konfigurierbaren URL eine kleine JSON-Datei und vergleicht
die dort gemeldete Version mit der aktuell installierten. Läuft im
Hintergrund-Thread, damit das App-Fenster nicht blockiert.

Erwartetes JSON-Format::

    {
      "version": "1.5.0",
      "download_url": "https://example.com/MA-PDF-Gateway-Setup-v1.5.0.exe",
      "notes": "Kurze Release-Notes (String oder Liste)"
    }

Felder ``download_url`` und ``notes`` sind optional. Wenn die URL leer
ist oder der Abruf scheitert, gibt es kein Update – wir loggen den Fehler
aber, damit Fehlkonfigurationen sichtbar werden.
"""
from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from typing import Callable

import requests

from . import __version__
from .logging_setup import logger


@dataclass(frozen=True)
class UpdateInfo:
    """Beschreibt eine verfügbare neue Version."""
    version: str
    download_url: str
    notes: str


def is_newer(remote: str, local: str = __version__) -> bool:
    """True wenn ``remote`` semantisch neuer als ``local`` ist.

    Verwendet ein einfaches int-Tuple-Vergleichsschema. Bei Parse-Fehlern
    (z.B. Strings im Versionsteil) wird konservativ False zurückgegeben."""
    try:
        r = _parse(remote)
        l = _parse(local)
        return r > l
    except Exception:
        logger.debug("Versionsvergleich gescheitert: %r vs %r", remote, local, exc_info=True)
        return False


def check_async(
    url: str,
    callback: Callable[[UpdateInfo | None], None],
    timeout: float = 5.0,
) -> None:
    """Startet den Check im Hintergrund. Der Callback wird im selben
    Thread aufgerufen, in dem ``check_async`` läuft, nicht im UI-Thread –
    der Aufrufer muss ggf. selbst ``after(0, ...)`` benutzen.
    Wenn ``url`` leer ist, läuft sofort callback(None)."""
    if not url:
        callback(None)
        return

    def worker() -> None:
        result = _fetch(url, timeout=timeout)
        callback(result)

    threading.Thread(target=worker, daemon=True, name="update-check").start()


# ---------------------------------------------------------------- intern

def _parse(version: str) -> tuple[int, ...]:
    return tuple(int(x) for x in version.strip().lstrip("v").split("."))


def _fetch(url: str, timeout: float) -> UpdateInfo | None:
    try:
        resp = requests.get(url, timeout=timeout, headers={"User-Agent": f"MA-PDF-Gateway/{__version__}"})
        resp.raise_for_status()
        data = resp.json()
    except (requests.RequestException, ValueError, json.JSONDecodeError):
        logger.exception("Update-Check fehlgeschlagen: %s", url)
        return None

    if not isinstance(data, dict):
        logger.warning("Update-Check: ungültiges JSON-Format (kein Objekt): %r", type(data).__name__)
        return None

    remote_version = str(data.get("version", "")).strip()
    if not remote_version:
        logger.warning("Update-Check: kein 'version'-Feld in der Antwort")
        return None

    if not is_newer(remote_version):
        logger.info("Update-Check: keine neuere Version verfügbar (remote=%s, local=%s)",
                    remote_version, __version__)
        return None

    notes_raw = data.get("notes", "")
    if isinstance(notes_raw, list):
        notes = "\n".join(f"• {item}" for item in notes_raw)
    else:
        notes = str(notes_raw).strip()

    info = UpdateInfo(
        version=remote_version,
        download_url=str(data.get("download_url", "")).strip(),
        notes=notes,
    )
    logger.info("Update-Check: neue Version %s verfügbar", info.version)
    return info
