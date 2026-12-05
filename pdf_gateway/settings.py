"""Settings-Schicht: laden, migrieren, reparieren, speichern.

Trennt die Persistenz sauber von der UI ab. Bietet:

  * ``load()``  – liest die Settings vom Disk, migriert ältere Formate
                  und repariert kaputte JSON-Dateien automatisch.
  * ``save(d)`` – schreibt die Settings; Credentials gehen via security
                  in den Windows Credential Manager.
  * ``DEFAULTS`` – die Vorgabewerte für eine frische Installation.

Format-Versionierung:
    Settings-Dateien tragen ein Feld ``"_schema_version"``. Neue Versionen
    der App können daran erkennen, ob eine Migration nötig ist.
    Aktuelles Schema: 2 (1.3.0). Vorher: kein Feld -> Schema 1.
"""
from __future__ import annotations

import json
import os
import shutil
from datetime import datetime
from typing import Any

from .logging_setup import logger
from .paths import SETTINGS_FILE
from .security import (
    KEY_GEMINI_API_KEY,
    KEY_PAPERLESS_TOKEN,
    SECRET_KEYS,
    get_secret,
    is_secure_backend,
    set_secret,
)

CURRENT_SCHEMA_VERSION: int = 2

# Vorgaben für eine frische Installation. Die "geheimen" Felder ("token",
# "api_key") sind hier als leere Strings drin; gespeichert werden sie aber
# via security in den Credential-Manager, NICHT in die JSON-Datei.
DEFAULTS: dict[str, Any] = {
    "_schema_version": CURRENT_SCHEMA_VERSION,
    "url": "",
    "token": "",          # nur im Memory, nicht persistent in JSON
    "api_key": "",        # nur im Memory, nicht persistent in JSON
    # KI-Analyse: "ollama" (lokal auf diesem PC) oder "gemini" (Google-Cloud)
    "ai_provider": "ollama",
    "model": "gemini-2.5-flash",   # Gemini-Modell
    "ollama_model": "gemma4:12b",
    "auto_optimize": True,
    "opt_intensity": 60,
    "jpeg_quality": 75,
    # Letzte vom Nutzer gesehene App-Version (für den "Was ist neu"-Dialog).
    "last_seen_version": "",
    # Fenster-Position des Hauptfensters. Format Tk-Geometry "WxH+X+Y".
    # Leerer String = "noch nie gespeichert" -> auf Monitor zentrieren.
    "window_geometry": "",
    # True, wenn das Fenster beim letzten Schließen maximiert war ('zoomed').
    "window_maximized": False,
}

# Felder, die NIE in die JSON-Datei geschrieben werden (Credentials).
# Sie wandern stattdessen in den Windows Credential Manager.
_JSON_BLACKLIST: frozenset[str] = frozenset({"token", "api_key"})

# Mapping von Settings-Feld -> Credential-Manager-Schlüssel
_SECRET_FIELD_MAP: dict[str, str] = {
    "token": KEY_PAPERLESS_TOKEN,
    "api_key": KEY_GEMINI_API_KEY,
}


def load() -> dict[str, Any]:
    """Lädt die Settings vom Disk. Repariert kaputte Dateien (Backup +
    Defaults) und migriert ältere Schemas auf das aktuelle Layout.
    """
    data = dict(DEFAULTS)

    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                disk = json.load(f)
            if not isinstance(disk, dict):
                raise ValueError(f"Settings-Datei enthält kein JSON-Objekt: {type(disk).__name__}")
            data.update(disk)
        except (OSError, json.JSONDecodeError, ValueError) as e:
            logger.exception("Settings-Datei beschädigt – mache Backup und nutze Defaults")
            _backup_corrupt_file(reason=str(e))
            data = dict(DEFAULTS)

    # Schema-Migration
    schema = int(data.get("_schema_version", 1))
    if schema < CURRENT_SCHEMA_VERSION:
        data = _migrate(data, from_schema=schema)
        data["_schema_version"] = CURRENT_SCHEMA_VERSION
        # Migration ans Disk schreiben, damit beim nächsten Start nichts
        # mehr migriert werden muss.
        try:
            save(data)
            logger.info("Settings migriert von Schema %d -> %d", schema, CURRENT_SCHEMA_VERSION)
        except OSError:
            logger.exception("Settings-Migration konnte nicht persistiert werden")

    # Credentials aus dem sicheren Speicher nachladen
    for field, key in _SECRET_FIELD_MAP.items():
        value = get_secret(key)
        if value:
            data[field] = value
        elif data.get(field):
            # Wert ist im dict (z.B. nach Migration), aber noch nicht im
            # Credential-Manager – jetzt nachholen.
            try:
                set_secret(key, data[field])
            except Exception:
                logger.exception("Credential konnte nicht in keyring übernommen werden: %s", key)

    if is_secure_backend():
        logger.info("Credentials werden im Windows Credential Manager gespeichert")
    else:
        logger.warning("Credentials werden im JSON-Klartext abgelegt (keyring nicht verfügbar)")

    return data


def save(settings: dict[str, Any]) -> None:
    """Schreibt die Settings auf Platte. Credentials gehen NICHT in die
    JSON-Datei, sondern in den Credential-Manager."""
    # 1. Credentials ablegen (oder löschen, wenn leer)
    for field, key in _SECRET_FIELD_MAP.items():
        try:
            set_secret(key, str(settings.get(field, "")))
        except Exception:
            logger.exception("Credential konnte nicht gespeichert werden: %s", key)

    # 2. JSON-sicheres Dict erzeugen (ohne Secrets) und schreiben
    safe = {k: v for k, v in settings.items() if k not in _JSON_BLACKLIST}
    safe["_schema_version"] = CURRENT_SCHEMA_VERSION

    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(safe, f, indent=2, ensure_ascii=False)

    # Best-effort Permissions (auf Windows eingeschränkt wirksam)
    try:
        os.chmod(SETTINGS_FILE, 0o600)
    except OSError:
        logger.debug("chmod auf Settings-Datei nicht möglich", exc_info=True)


# ---------------------------------------------------------------- intern

def _backup_corrupt_file(reason: str) -> None:
    """Verschiebt eine kaputte Settings-Datei zur Seite, damit der nächste
    Start nicht erneut darüber stolpert."""
    try:
        if not os.path.exists(SETTINGS_FILE):
            return
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup = SETTINGS_FILE + f".broken-{ts}"
        shutil.move(SETTINGS_FILE, backup)
        logger.info("Beschädigte Settings nach %s verschoben (Grund: %s)", backup, reason)
    except OSError:
        logger.exception("Backup der beschädigten Settings-Datei fehlgeschlagen")


def _migrate(data: dict[str, Any], from_schema: int) -> dict[str, Any]:
    """Migriert eine alte Settings-Struktur auf das aktuelle Schema.

    Aktuell relevant: Schema 1 -> 2 (Version 1.2.0 -> 1.3.0): Credentials
    wandern aus dem JSON in den Windows Credential Manager. Die Token-/
    Key-Werte landen via security.set_secret im Credential-Manager und
    werden aus dem JSON-Pfad entfernt.
    """
    if from_schema < 2:
        for field, key in _SECRET_FIELD_MAP.items():
            legacy_value = data.get(field, "")
            if legacy_value:
                try:
                    set_secret(key, legacy_value)
                    logger.info("Credential migriert in keyring: %s", key)
                except Exception:
                    logger.exception(
                        "Credential konnte nicht in keyring migriert werden – "
                        "bleibt vorerst in den Settings. Schlüssel: %s", key
                    )
    return data
