"""Sichere Ablage von Credentials (Paperless-Token, Gemini-API-Key).

Nutzt unter Windows den Credential Manager via ``keyring``. Die Werte
werden DPAPI-verschlüsselt und sind nur unter dem aktuellen Windows-
Benutzerkonto entschlüsselbar – deutlich sicherer als Klartext in der
JSON-Settings-Datei.

Falls keyring zur Laufzeit nicht verfügbar ist (z.B. fehlender Backend-
Service), fallen alle Funktionen transparent auf einen In-Memory-Cache
zurück. Die Settings-Schicht ist auch darauf vorbereitet und schreibt
die Werte dann zusätzlich in die JSON-Datei – sodass die App auf jeden
Fall lauffähig bleibt.
"""
from __future__ import annotations

from typing import Final

from .logging_setup import logger

# Service-Name im Credential Manager. NICHT ändern, sonst werden bereits
# gespeicherte Credentials nicht mehr gefunden.
KEYRING_SERVICE: Final[str] = "MA-PDF-Gateway"

# Bekannte Credential-Schlüssel
KEY_PAPERLESS_TOKEN: Final[str] = "paperless_token"
KEY_GEMINI_API_KEY: Final[str] = "gemini_api_key"

SECRET_KEYS: Final[tuple[str, ...]] = (KEY_PAPERLESS_TOKEN, KEY_GEMINI_API_KEY)

_keyring_available: bool | None = None
_memory_fallback: dict[str, str] = {}


def _ensure_keyring() -> bool:
    """Lazy-Probing, ob keyring funktioniert. Cached das Ergebnis.

    Aufräum-Garantie: der Probe-Eintrag wird in jedem Fall versucht zu
    löschen – auch wenn der Roundtrip insgesamt fehlschlägt – damit kein
    ``__probe__``-Leftover im Credential Manager liegen bleibt.
    """
    global _keyring_available
    if _keyring_available is not None:
        return _keyring_available
    try:
        import keyring  # noqa: F401
        # Test-Schreiben. Wenn das schon scheitert, ist keyring nicht nutzbar.
        keyring.set_password(KEYRING_SERVICE, "__probe__", "ok")
        _keyring_available = True
        logger.info("Credential-Speicher (keyring) verfügbar")
    except Exception:
        _keyring_available = False
        logger.warning(
            "keyring nicht verfügbar – Credentials werden im Klartext in der "
            "Settings-Datei abgelegt. Details:",
            exc_info=True,
        )

    # Probe-Eintrag aufräumen (best effort, in beiden Pfaden).
    try:
        import keyring as _kr
        _kr.delete_password(KEYRING_SERVICE, "__probe__")
    except Exception:
        pass

    return _keyring_available


def get_secret(key: str) -> str:
    """Liest einen Credential-Wert aus dem sicheren Speicher.

    Liefert immer einen String – leer, wenn nichts gespeichert ist oder ein
    Fehler auftritt. So bricht die App nie an einem fehlenden Credential.
    """
    if _ensure_keyring():
        try:
            import keyring
            value = keyring.get_password(KEYRING_SERVICE, key)
            return value or ""
        except Exception:
            logger.exception("Lesen aus keyring fehlgeschlagen: %s", key)
    return _memory_fallback.get(key, "")


def set_secret(key: str, value: str) -> None:
    """Speichert einen Credential-Wert. Leer-String löscht den Eintrag."""
    if not value:
        delete_secret(key)
        return

    if _ensure_keyring():
        try:
            import keyring
            keyring.set_password(KEYRING_SERVICE, key, value)
            # Bei erfolgreichem Schreiben aus dem Memory-Fallback entfernen
            _memory_fallback.pop(key, None)
            return
        except Exception:
            logger.exception("Schreiben in keyring fehlgeschlagen: %s", key)
    _memory_fallback[key] = value


def delete_secret(key: str) -> None:
    """Entfernt einen Credential-Wert (idempotent)."""
    if _ensure_keyring():
        try:
            import keyring
            try:
                keyring.delete_password(KEYRING_SERVICE, key)
            except Exception:
                # Eintrag existierte nicht – kein Problem
                pass
        except Exception:
            logger.exception("Löschen aus keyring fehlgeschlagen: %s", key)
    _memory_fallback.pop(key, None)


def is_secure_backend() -> bool:
    """True, wenn echtes Backend (Windows Credential Manager) genutzt wird.
    False, wenn nur der In-Memory-Fallback aktiv ist."""
    return bool(_ensure_keyring())
