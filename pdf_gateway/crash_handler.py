"""Globaler Crash-Handler.

Fängt unhandled Exceptions im Haupt-Thread (``sys.excepthook``), in
Worker-Threads (``threading.excepthook``) und in Tkinter-Callbacks
(``Tk.report_callback_exception``). Schreibt den vollständigen
Stack-Trace ins gateway.log und zeigt dem Nutzer einen freundlichen
Dialog mit "Log öffnen"-Button – statt eines stillen Crashs oder einer
nackten Tk-Fehlerbox.

Wird einmalig per ``install_crash_handler(root)`` vom Entry-Point
installiert, sobald das Tk-Root-Fenster existiert.
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import tkinter as tk
import traceback
from typing import Any

from .logging_setup import logger
from .paths import LOG_FILE

# Verhindert, dass mehrere Dialoge gleichzeitig aufpoppen, wenn z.B. ein
# Render-Loop wiederholt crasht.
_dialog_open = False


def install_crash_handler(root: tk.Tk | None = None) -> None:
    """Installiert die globalen Exception-Hooks. ``root`` ist optional –
    wenn gesetzt, werden Dialoge an dieses Fenster gebunden."""
    sys.excepthook = lambda et, ev, tb: _handle_exception(et, ev, tb, source="main", root=root)
    threading.excepthook = lambda args: _handle_exception(
        args.exc_type, args.exc_value, args.exc_traceback,
        source=f"thread:{args.thread.name if args.thread else '?'}", root=root,
    )
    if root is not None:
        def tk_handler(exc_type: type[BaseException], exc_value: BaseException, tb: Any) -> None:
            _handle_exception(exc_type, exc_value, tb, source="tk-callback", root=root)
        root.report_callback_exception = tk_handler  # type: ignore[method-assign]
    logger.info("Crash-Handler installiert")


def _handle_exception(
    exc_type: type[BaseException],
    exc_value: BaseException,
    tb: Any,
    source: str,
    root: tk.Tk | None,
) -> None:
    # KeyboardInterrupt durchreichen, sonst ist Strg+C nicht möglich
    if issubclass(exc_type, KeyboardInterrupt):
        if hasattr(sys, "__excepthook__"):
            sys.__excepthook__(exc_type, exc_value, tb)
        return

    formatted = "".join(traceback.format_exception(exc_type, exc_value, tb))
    logger.error("UNHANDLED EXCEPTION [%s]\n%s", source, formatted)

    # GUI-Dialog nur, wenn ein Tk-Root vorhanden ist und nicht schon einer offen ist
    if root is None:
        return
    global _dialog_open
    if _dialog_open:
        return

    try:
        # Wird ggf. aus Worker-Thread gerufen – an Mainloop weiterreichen
        root.after(0, lambda: _show_dialog(root, exc_type, exc_value))
    except Exception:
        # Wenn nicht mal das Dialog-Posten klappt, ist die App eh tot
        logger.exception("Crash-Dialog konnte nicht angezeigt werden")


def _show_dialog(root: tk.Tk, exc_type: type[BaseException], exc_value: BaseException) -> None:
    global _dialog_open
    if _dialog_open:
        return
    _dialog_open = True

    # Lokaler Import, um Zirkularimport zu vermeiden
    from .util import center_window_on_screen
    from .widgets import apply_icon

    win = tk.Toplevel(root)
    win.title("Unerwarteter Fehler")
    win.resizable(True, True)
    win.minsize(380, 200)
    win.configure(bg="white")
    apply_icon(win)
    try:
        win.transient(root)
        win.grab_set()
    except Exception:
        pass

    main_f = tk.Frame(win, bg="white", padx=20, pady=20)
    main_f.pack(expand=True, fill="both")

    tk.Label(main_f, text="✘", font=("Segoe UI", 35), fg="#dc3545", bg="white").pack()
    tk.Label(
        main_f,
        text=(
            "Es ist ein unerwarteter Fehler aufgetreten.\n"
            "Die App läuft weiter, aber dieser Vorgang wurde abgebrochen.\n\n"
            f"{exc_type.__name__}: {str(exc_value)[:160]}"
        ),
        font=("Segoe UI", 10), bg="white", wraplength=420, justify="center",
    ).pack(pady=10, expand=True)

    btn_row = tk.Frame(main_f, bg="white")
    btn_row.pack(side="bottom", pady=5)

    def _open_log() -> None:
        try:
            if sys.platform.startswith("win"):
                os.startfile(LOG_FILE)  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", LOG_FILE])
        except Exception:
            logger.exception("Log konnte nicht geöffnet werden: %s", LOG_FILE)

    def _close() -> None:
        global _dialog_open
        _dialog_open = False
        win.destroy()

    tk.Button(
        btn_row, text="Log öffnen", width=14, command=_open_log,
        bg="#6c757d", fg="white", font=("Segoe UI", 10, "bold"),
        bd=0, relief="flat", cursor="hand2",
        activebackground="#5a6268", activeforeground="white", pady=5,
    ).pack(side="left", padx=5)

    tk.Button(
        btn_row, text="Schließen", width=14, command=_close,
        bg="#0078d7", fg="white", font=("Segoe UI", 10, "bold"),
        bd=0, relief="flat", cursor="hand2",
        activebackground="#005a9e", activeforeground="white", pady=5,
    ).pack(side="left", padx=5)

    win.protocol("WM_DELETE_WINDOW", _close)
    center_window_on_screen(win)
