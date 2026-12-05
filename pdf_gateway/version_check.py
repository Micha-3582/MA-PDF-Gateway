"""Update über GitHub-Releases: neue Version erkennen, Installer laden,
prüfen und still ausführen. Ohne UI.

Ein Release gilt als Update, wenn sein Tag (``v1.9.0``) neuer ist als die
laufende Version und es den Installer ``MA-PDF-Gateway-v1.9.0.exe`` samt
SHA-256-Prüfsumme (liefert GitHub je Anhang mit) enthält.
"""
from __future__ import annotations

import ctypes
import hashlib
import os
import subprocess
import sys
from dataclasses import dataclass
from typing import Callable
from urllib.parse import urlparse

import requests

from . import __version__
from .logging_setup import logger
from .paths import LOG_FILE, SETTINGS_DIR

# Repo, in dessen Releases die Installer liegen. Es muss ohne Anmeldung
# lesbar sein, sonst findet das Programm kein Update.
UPDATE_REPO: str = "Micha-3582/MA-PDF-Gateway"
LATEST_RELEASE_URL: str = f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest"

# Nur von diesen Servern wird ein Installer angenommen (auch nach Weiterleitung).
ALLOWED_DOWNLOAD_HOSTS: tuple[str, ...] = ("github.com", "githubusercontent.com")
ALLOWED_SCHEME: str = "https"

DOWNLOAD_DIR: str = os.path.join(SETTINGS_DIR, "Update")

# Der Installer wartet, solange dieser Mutex existiert (siehe installer.iss).
# Windows gibt ihn erst frei, wenn sich dieser Prozess beendet hat.
UPDATE_MUTEX: str = "MA-PDF-Gateway-Update"

_HEADERS: dict[str, str] = {
    "User-Agent": f"MA-PDF-Gateway/{__version__}",
    "Accept": "application/vnd.github+json",
}


class UpdateError(Exception):
    """Fehler beim Update. Die Meldung ist für den Nutzer gedacht."""


@dataclass(frozen=True)
class UpdateInfo:
    """Beschreibt eine verfügbare neue Version."""
    version: str
    asset_name: str
    download_url: str
    sha256: str
    size: int
    notes: str


def is_newer(remote: str, local: str = __version__) -> bool:
    """True wenn ``remote`` semantisch neuer als ``local`` ist.

    Verwendet ein einfaches int-Tuple-Vergleichsschema. Bei Parse-Fehlern
    (z.B. Strings im Versionsteil) wird konservativ False zurückgegeben."""
    try:
        return _parse(remote) > _parse(local)
    except Exception:
        logger.debug("Versionsvergleich gescheitert: %r vs %r", remote, local, exc_info=True)
        return False


def can_self_update() -> bool:
    """Nur die gebaute Windows-App kann sich selbst ersetzen."""
    return bool(getattr(sys, "frozen", False)) and sys.platform.startswith("win")


def fetch_latest(timeout: float = 8.0) -> UpdateInfo | None:
    """Fragt das neueste Release ab. None = Programm ist aktuell."""
    try:
        resp = requests.get(LATEST_RELEASE_URL, timeout=timeout, headers=_HEADERS)
        resp.raise_for_status()
        data = resp.json()
        version = str(data["tag_name"]).strip().lstrip("v")
        assets = data.get("assets") or []
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as exc:
        logger.info("Update-Prüfung fehlgeschlagen: %s", exc)
        raise UpdateError(
            "Die Update-Quelle ist nicht erreichbar.\n"
            "Bitte Internetverbindung prüfen und später erneut versuchen."
        ) from exc

    if not is_newer(version):
        logger.info("Update-Prüfung: aktuell (neu=%s, installiert=%s)", version, __version__)
        return None

    name = f"MA-PDF-Gateway-v{version}.exe"
    asset = next((a for a in assets if a.get("name") == name), None)
    digest = str((asset or {}).get("digest") or "")
    if asset is None or not digest.startswith("sha256:"):
        logger.warning("Release %s ohne passenden Installer oder Prüfsumme", version)
        raise UpdateError(f"Version {version} ist angekündigt, aber ohne gültigen Installer.")

    logger.info("Update-Prüfung: neue Version %s verfügbar", version)
    return UpdateInfo(
        version=version,
        asset_name=name,
        download_url=str(asset.get("browser_download_url", "")),
        sha256=digest.removeprefix("sha256:").lower(),
        size=int(asset.get("size") or 0),
        notes=str(data.get("body") or "").strip(),
    )


def download(info: UpdateInfo, progress: Callable[[float], None] | None = None) -> str:
    """Lädt den Installer, vergleicht Größe und Prüfsumme, liefert den Pfad.

    ``progress`` bekommt Werte von 0.0 bis 1.0.
    """
    _require_trusted(info.download_url)
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    _remove_old_downloads()
    target = os.path.join(DOWNLOAD_DIR, info.asset_name)
    partial = target + ".part"
    digest = hashlib.sha256()
    done = 0
    try:
        with requests.get(info.download_url, headers={"User-Agent": _HEADERS["User-Agent"]},
                          stream=True, timeout=(8, 60)) as resp:
            resp.raise_for_status()
            _require_trusted(resp.url)
            with open(partial, "wb") as f:
                for chunk in resp.iter_content(chunk_size=256 * 1024):
                    f.write(chunk)
                    digest.update(chunk)
                    done += len(chunk)
                    if progress and info.size:
                        progress(min(done / info.size, 1.0))
        if (info.size and done != info.size) or digest.hexdigest() != info.sha256:
            raise UpdateError(
                "Der heruntergeladene Installer ist beschädigt oder verändert "
                "(Prüfsumme passt nicht). Es wurde nichts installiert."
            )
        os.replace(partial, target)
    except (requests.RequestException, OSError) as exc:
        logger.exception("Update-Download fehlgeschlagen")
        raise UpdateError("Der Download ist fehlgeschlagen. Bitte später erneut versuchen.") from exc
    finally:
        if os.path.exists(partial):
            try:
                os.remove(partial)
            except OSError:
                logger.debug("Teil-Download konnte nicht entfernt werden", exc_info=True)
    return target


def start_installer(path: str) -> None:
    """Startet den Installer still. Der Aufrufer muss die App danach beenden;
    der Installer startet sie anschließend neu (``/RESTARTAPP=1``)."""
    env = dict(os.environ)
    # Die neu gestartete PyInstaller-App darf nichts von dieser Instanz erben.
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    if sys.platform.startswith("win"):
        ctypes.windll.kernel32.SetDllDirectoryW(None)
        ctypes.windll.kernel32.CreateMutexW(None, False, UPDATE_MUTEX)
    log = os.path.join(os.path.dirname(LOG_FILE), "update-install.log")
    try:
        subprocess.Popen(
            [path, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/RESTARTAPP=1", f"/LOG={log}"],
            env=env, close_fds=True,
            creationflags=getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
    except OSError as exc:
        logger.exception("Installer konnte nicht gestartet werden: %s", path)
        raise UpdateError("Der Installer konnte nicht gestartet werden.") from exc
    logger.info("Update-Installer gestartet: %s", path)


# ---------------------------------------------------------------- intern

def _parse(version: str) -> tuple[int, ...]:
    return tuple(int(x) for x in version.strip().lstrip("v").split("."))


def _require_trusted(url: str) -> None:
    parts = urlparse(url)
    host = (parts.hostname or "").lower()
    trusted = any(host == h or host.endswith("." + h) for h in ALLOWED_DOWNLOAD_HOSTS)
    if parts.scheme != ALLOWED_SCHEME or not trusted:
        logger.warning("Update: Download-Adresse abgelehnt (%s://%s)", parts.scheme, host)
        raise UpdateError("Die Download-Adresse des Updates ist nicht vertrauenswürdig.")


def _remove_old_downloads() -> None:
    for name in os.listdir(DOWNLOAD_DIR):
        try:
            os.remove(os.path.join(DOWNLOAD_DIR, name))
        except OSError:
            logger.debug("Alter Download bleibt liegen: %s", name, exc_info=True)
