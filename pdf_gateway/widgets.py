"""Wiederverwendbare UI-Bausteine.

Enthält:
  * ``apply_icon``     – setzt das App-Icon auf ein Toplevel.
  * ``ToolTip``        – Hilfetext-Tooltip für AKTIVE Widgets (mit Delay).
  * ``DisabledToolTip``– zeigt Text nur, wenn das Widget disabled ist
                         (alter, weiterhin verwendeter Verhalten-Modus).
  * ``InfoDialog``     – modaler Hinweis-/Fortschritts-Dialog mit
                         optionalem zweiten Action-Button.
  * ``MichaDialog``    – Backward-Compat-Alias auf InfoDialog.
  * ``LoadingSpinner`` – kleiner, frei laufender Spinner.
  * ``ProgressDialog`` – modaler Dialog mit Fortschrittsbalken + Prozent.
"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk
from typing import Callable

from PIL import Image, ImageTk

from .logging_setup import logger
from .paths import resource_path
from .util import center_window, center_window_on_screen


def apply_icon(window: tk.Misc) -> None:
    """Setzt das App-Icon auf ein Toplevel-Fenster. Tolerant gegenüber
    Backends, die ``iconbitmap`` nicht unterstützen."""
    p = resource_path("icon.ico")
    if not os.path.exists(p):
        return
    try:
        window.iconbitmap(p)  # type: ignore[attr-defined]
    except Exception:
        try:
            img = ImageTk.PhotoImage(Image.open(p))
            window.tk.call("wm", "iconphoto", window._w, img)  # type: ignore[attr-defined]
        except Exception:
            logger.debug("Icon konnte nicht gesetzt werden", exc_info=True)


# ============================================================== Tooltips

class _BaseToolTip:
    """Gemeinsame Tooltip-Logik mit Delay + Anti-Flicker."""

    DELAY_MS = 400

    def __init__(self, widget: tk.Widget, get_text_func: Callable[[], str]) -> None:
        self.widget = widget
        self.get_text_func = get_text_func
        self.tooltip: tk.Toplevel | None = None
        self._after_id: str | None = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _should_show(self) -> bool:
        raise NotImplementedError

    def _schedule(self, _event: tk.Event | None = None) -> None:
        if self._after_id is not None:
            self.widget.after_cancel(self._after_id)
        self._after_id = self.widget.after(self.DELAY_MS, self._show)

    def _show(self) -> None:
        self._after_id = None
        if not self._should_show():
            return
        text = self.get_text_func()
        if not text:
            return
        x = self.widget.winfo_rootx() + 20
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.tooltip = tk.Toplevel(self.widget)
        self.tooltip.wm_overrideredirect(True)
        self.tooltip.wm_geometry(f"+{x}+{y}")
        tk.Label(
            self.tooltip, text=text, background="#333", foreground="white",
            font=("Segoe UI", 9), padx=6, pady=3,
        ).pack()

    def _hide(self, _event: tk.Event | None = None) -> None:
        if self._after_id is not None:
            self.widget.after_cancel(self._after_id)
            self._after_id = None
        if self.tooltip is not None:
            self.tooltip.destroy()
            self.tooltip = None


class ToolTip(_BaseToolTip):
    """Tooltip, der bei jedem Hover auf dem Widget erscheint (mit Delay)."""

    def _should_show(self) -> bool:
        return True


class DisabledToolTip(_BaseToolTip):
    """Tooltip, der nur erscheint, wenn das Widget disabled ist.

    Damit lassen sich Hinweise zeigen wie *"API-Key fehlt"* auf einem
    deaktivierten Button, ohne den aktiven Zustand mit Tooltips zu fluten.
    Entspricht dem alten Verhalten der ursprünglichen ToolTip-Klasse.
    """

    def _should_show(self) -> bool:
        try:
            return str(self.widget["state"]) == tk.DISABLED
        except tk.TclError:
            return False


# ============================================================== InfoDialog

class InfoDialog(tk.Toplevel):
    """Modaler Hinweis-/Fortschritts-Dialog.

    Args:
        parent:       Eltern-Fenster.
        title:        Fenstertitel.
        message:      Anzeige-Text.
        is_error:     True → rotes ``✘``, sonst grünes ``✔``.
        show_ok:      False → kein Icon und kein OK-Button (z.B. für
                      Wartedialoge, die vom Aufrufer per ``.destroy()``
                      geschlossen werden).
        action_label: Optionaler Text für einen zusätzlichen Button neben OK.
        action:       Callback für den Action-Button. Wird vor ``destroy()``
                      ausgeführt.
    """

    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        message: str,
        is_error: bool = False,
        show_ok: bool = True,
        action_label: str | None = None,
        action: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.title(title)
        self.resizable(True, True)
        self.minsize(380, 180)
        self.configure(bg="white")
        self.transient(parent)
        self.grab_set()
        apply_icon(self)

        main_f = tk.Frame(self, bg="white", padx=20, pady=20)
        main_f.pack(expand=True, fill="both")

        if show_ok:
            icon = "✘" if is_error else "✔"
            color = "#dc3545" if is_error else "#28a745"
            tk.Label(main_f, text=icon, font=("Segoe UI", 35), fg=color, bg="white").pack()

        msg_lbl = tk.Label(
            main_f, text=message, font=("Segoe UI", 10), bg="white",
            wraplength=370, justify="center",
        )
        msg_lbl.pack(pady=15, expand=True)
        # wraplength dynamisch an Fensterbreite koppeln – verhindert Clipping
        # bei hoher DPI-Skalierung oder wenn der Nutzer das Fenster verbreitert.
        self.bind("<Configure>", lambda e: msg_lbl.config(wraplength=max(200, e.width - 60))
                  if e.widget is self else None)

        if show_ok:
            btn_row = tk.Frame(main_f, bg="white")
            btn_row.pack(side="bottom", pady=5)

            if action_label and action is not None:
                def _do_action() -> None:
                    try:
                        action()
                    finally:
                        self.destroy()

                tk.Button(
                    btn_row, text=action_label, width=18, command=_do_action,
                    bg="#6c757d", fg="white", font=("Segoe UI", 10, "bold"),
                    bd=0, relief="flat", cursor="hand2",
                    activebackground="#5a6268", activeforeground="white", pady=5,
                ).pack(side="left", padx=5)

            tk.Button(
                btn_row, text="OK", width=15, command=self.destroy,
                bg="#0078d7", fg="white", font=("Segoe UI", 10, "bold"),
                bd=0, relief="flat", cursor="hand2",
                activebackground="#005a9e", activeforeground="white", pady=5,
            ).pack(side="left", padx=5)

        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Return>", lambda _e: self.destroy() if show_ok else None)
        center_window_on_screen(self)


# Backward-compat alias
MichaDialog = InfoDialog


# ============================================================== ConfirmDialog

class ConfirmDialog(tk.Toplevel):
    """Bestätigungs-Dialog mit Ja/Nein. ``.result`` ist True bei Bestätigung.

    Nutzung:
        dlg = ConfirmDialog(parent, "Senden?", "5 Dokumente an https://… ?")
        parent.wait_window(dlg)
        if dlg.result:
            ...
    """

    def __init__(
        self,
        parent: tk.Misc,
        title: str,
        message: str,
        confirm_label: str = "Senden",
        cancel_label: str = "Abbrechen",
    ) -> None:
        super().__init__(parent)
        self.result: bool = False
        self.title(title)
        self.resizable(True, True)
        self.minsize(380, 200)
        self.configure(bg="white")
        self.transient(parent)
        self.grab_set()
        apply_icon(self)

        main_f = tk.Frame(self, bg="white", padx=20, pady=20)
        main_f.pack(expand=True, fill="both")

        tk.Label(main_f, text="?", font=("Segoe UI", 35, "bold"), fg="#0078d7", bg="white").pack()
        msg_lbl = tk.Label(
            main_f, text=message, font=("Segoe UI", 10), bg="white",
            wraplength=390, justify="center",
        )
        msg_lbl.pack(pady=15, expand=True)
        # wraplength dynamisch koppeln – verhindert Clipping bei hoher DPI-Skalierung.
        self.bind("<Configure>", lambda e: msg_lbl.config(wraplength=max(200, e.width - 60))
                  if e.widget is self else None)

        btn_row = tk.Frame(main_f, bg="white")
        btn_row.pack(side="bottom", pady=5)

        def _confirm() -> None:
            self.result = True
            self.destroy()

        def _cancel() -> None:
            self.result = False
            self.destroy()

        tk.Button(
            btn_row, text=cancel_label, width=14, command=_cancel,
            bg="#6c757d", fg="white", font=("Segoe UI", 10, "bold"),
            bd=0, relief="flat", cursor="hand2",
            activebackground="#5a6268", activeforeground="white", pady=5,
        ).pack(side="left", padx=5)

        tk.Button(
            btn_row, text=confirm_label, width=14, command=_confirm,
            bg="#28a745", fg="white", font=("Segoe UI", 10, "bold"),
            bd=0, relief="flat", cursor="hand2",
            activebackground="#218838", activeforeground="white", pady=5,
        ).pack(side="left", padx=5)

        self.bind("<Escape>", lambda _e: _cancel())
        self.bind("<Return>", lambda _e: _confirm())
        center_window_on_screen(self)


# ============================================================== Spinner / Progress

class LoadingSpinner(tk.Canvas):
    """Kleiner kreisrunder Lade-Spinner (30x30)."""

    def __init__(self, master: tk.Misc, **kwargs) -> None:
        super().__init__(master, width=30, height=30, bg="white", highlightthickness=0, **kwargs)
        self.angle = 0
        self.running = False

    def start(self) -> None:
        if not self.running:
            self.running = True
            self.rotate()

    def stop(self) -> None:
        self.running = False
        self.delete("all")

    def rotate(self) -> None:
        if not self.running:
            return
        self.delete("all")
        self.create_arc(5, 5, 25, 25, start=self.angle, extent=120,
                        outline="#6f42c1", width=3, style="arc")
        self.angle = (self.angle + 20) % 360
        self.after(50, self.rotate)


class ProgressDialog(tk.Toplevel):
    """Modaler Dialog mit Fortschrittsbalken und Status-Text.

    Nutzung (im Worker-Thread per ``master.after(0, ...)``-Callbacks):

        dlg = ProgressDialog(parent, "Sende…", total=len(files))
        dlg.update_progress(current=1, label="Datei A")
        dlg.update_progress(current=2, label="Datei B")
        dlg.close()
    """

    def __init__(self, parent: tk.Misc, title: str, total: int) -> None:
        super().__init__(parent)
        self.title(title)
        self.resizable(True, False)
        self.minsize(380, 140)
        self.configure(bg="white")
        self.transient(parent)
        self.grab_set()
        apply_icon(self)

        self._total = max(1, total)

        main_f = tk.Frame(self, bg="white", padx=20, pady=20)
        main_f.pack(expand=True, fill="both")

        self._label_status = tk.Label(
            main_f, text="Wird vorbereitet…", font=("Segoe UI", 10),
            bg="white", anchor="w", wraplength=400, justify="left",
        )
        self._label_status.pack(fill="x")
        self.bind("<Configure>", lambda e: self._label_status.config(wraplength=max(200, e.width - 60))
                  if e.widget is self else None)

        self._bar = ttk.Progressbar(
            main_f, orient="horizontal", mode="determinate",
            maximum=self._total, length=400,
        )
        self._bar.pack(fill="x", pady=(15, 5))

        self._label_count = tk.Label(
            main_f, text=f"0 / {self._total}", font=("Segoe UI", 9),
            bg="white", fg="#666",
        )
        self._label_count.pack(anchor="e")

        # Schließen verhindern (außer per close())
        self.protocol("WM_DELETE_WINDOW", lambda: None)
        center_window_on_screen(self)

    def update_progress(self, current: int, label: str | None = None) -> None:
        """Setzt den Fortschritts-Balken und (optional) den Status-Text."""
        current = max(0, min(current, self._total))
        self._bar["value"] = current
        self._label_count.config(text=f"{current} / {self._total}")
        if label is not None:
            self._label_status.config(text=label)
        self.update_idletasks()

    def close(self) -> None:
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()
