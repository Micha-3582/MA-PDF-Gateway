"""Single-Instance-Lock.

Stellt sicher, dass nur eine App-Instanz pro Nutzer gleichzeitig läuft.
Beim zweiten Start wird das vorhandene Fenster nach vorne geholt, danach
beendet sich der zweite Prozess.

Implementierung:
  * Lock-Datei unter ``%USERPROFILE%/Documents/MA-PDF Gateway/.lock``
    enthält die PID des laufenden Prozesses.
  * Der Datei-Inhalt wird beim Start gegen die Prozessliste geprüft.
    Lebt der Prozess nicht mehr (z.B. nach Hard-Crash), wird die Lock-
    Datei einfach überschrieben (Stale-Lock-Recovery).
  * Wenn der Prozess noch lebt: ``_focus_other_window()`` versucht via
    Win32-API das Fenster der ersten Instanz nach vorne zu holen.
"""
from __future__ import annotations

import atexit
import ctypes
import os
import sys
from typing import Optional

from .logging_setup import logger
from .paths import SETTINGS_DIR

LOCK_FILE: str = os.path.join(SETTINGS_DIR, ".lock")
WINDOW_TITLE_PREFIX: str = "MA-PDF Gateway"


def acquire_lock() -> tuple[bool, Optional[int]]:
    """Versucht, die Lock-Datei zu beanspruchen.

    Returns:
        (True, None)        – Lock erworben, App darf starten.
        (False, other_pid)  – Eine andere Instanz läuft schon (PID zurück).
    """
    # 1) Stale lock recovery
    other_pid = _read_lock_pid()
    if other_pid is not None and _process_alive(other_pid):
        logger.info("Single-Instance: andere Instanz aktiv (PID %d)", other_pid)
        return False, other_pid

    if other_pid is not None:
        logger.info("Single-Instance: stale lock entdeckt (PID %d nicht aktiv), überschreibe", other_pid)

    # 2) Eigene PID schreiben
    try:
        with open(LOCK_FILE, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
    except OSError:
        # Wenn wir nicht schreiben können, lieber durchlassen als blockieren
        logger.exception("Single-Instance: Lock-Datei konnte nicht geschrieben werden")
        return True, None

    atexit.register(release_lock)
    logger.info("Single-Instance: Lock erworben (PID %d)", os.getpid())
    return True, None


def release_lock() -> None:
    """Entfernt die Lock-Datei beim sauberen Beenden."""
    try:
        if os.path.exists(LOCK_FILE):
            os.remove(LOCK_FILE)
    except OSError:
        logger.debug("Single-Instance: Lock konnte nicht entfernt werden", exc_info=True)


def focus_existing_window() -> None:
    """Versucht, das Fenster der bereits laufenden Instanz nach vorne zu
    holen. Auf Windows via Win32-API. Auf anderen Plattformen: no-op."""
    if not sys.platform.startswith("win"):
        return
    try:
        user32 = ctypes.windll.user32
        EnumWindows = user32.EnumWindows
        EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_int, ctypes.c_int)

        SW_RESTORE = 9
        found_hwnd: list[int] = []

        def callback(hwnd: int, _lparam: int) -> bool:
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length == 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if buf.value.startswith(WINDOW_TITLE_PREFIX):
                found_hwnd.append(hwnd)
                return False  # stop enumeration
            return True

        EnumWindows(EnumWindowsProc(callback), 0)
        for hwnd in found_hwnd:
            user32.ShowWindow(hwnd, SW_RESTORE)
            user32.SetForegroundWindow(hwnd)
            logger.info("Single-Instance: vorhandenes Fenster fokussiert (hwnd %d)", hwnd)
    except Exception:
        logger.exception("Single-Instance: Fenster-Fokus fehlgeschlagen")


# ---------------------------------------------------------------- intern

def _read_lock_pid() -> Optional[int]:
    if not os.path.exists(LOCK_FILE):
        return None
    try:
        with open(LOCK_FILE, "r", encoding="utf-8") as f:
            content = f.read().strip()
        return int(content) if content else None
    except (OSError, ValueError):
        return None


def _process_alive(pid: int) -> bool:
    """Prüft (best effort), ob der PID noch lebt. Auf Windows via
    ``OpenProcess`` mit ``PROCESS_QUERY_LIMITED_INFORMATION``."""
    if sys.platform.startswith("win"):
        try:
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not handle:
                return False
            exit_code = ctypes.c_ulong(0)
            STILL_ACTIVE = 259
            ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))
            kernel32.CloseHandle(handle)
            return bool(ok) and exit_code.value == STILL_ACTIVE
        except Exception:
            return False
    # POSIX-Fallback
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False
