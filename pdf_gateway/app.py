"""Hauptfenster (``PaperlessNextGen``) – Workflow von Drag&Drop bis
Upload-an-Paperless oder lokales Speichern.
"""
from __future__ import annotations

import io
import os
import sys
import threading
import tkinter as tk
import uuid
import webbrowser
from datetime import datetime
from tkinter import filedialog, ttk
from typing import Any, Callable

import fitz
import img2pdf
import requests
from PIL import Image
from tkinterdnd2 import DND_FILES, TkinterDnD

from . import __version__
from . import ai
from . import settings as settings_module
from . import version_check
from .constants import (
    CATEGORIES,
    EDIT_RENDER_ZOOM,
    EXPORT_A4_LONG_PX,
    EXPORT_A4_SHORT_PX,
    EXPORT_DPI,
    SMART_MIN_TEXT_PER_PAGE,
    TILE_W,
)
from .file_tile import FileTile
from .image_ops import enhance_document_image
from .logging_setup import logger
from .paths import TEMP_DIR
from .pdf_ops import (
    UnsupportedImageError,
    calculate_safe_matrix,
    convert_text_to_pdf,
    get_compressed_pdf_bytes,
    normalize_pdf_to_a4,
    shrink_oversized_images,
)
from .about import show_about
from .reorder_window import VisualReorderWindow
from .whats_new import should_show as should_show_release_notes, show_release_notes
from .util import center_window, center_window_on_screen, sanitize_filename
from .widgets import (
    ConfirmDialog,
    DisabledToolTip,
    InfoDialog,
    LoadingSpinner,
    ProgressDialog,
    ToolTip,
    apply_icon,
)


class PaperlessNextGen(TkinterDnD.Tk):  # type: ignore[misc]
    """Hauptfenster der Anwendung."""

    def __init__(self) -> None:
        super().__init__()
        self.title(f"MA-PDF Gateway v{__version__}")
        self.configure(bg="#f5f5f5")

        self.file_data_list: list[dict[str, Any]] = []
        self.selected_paths: list[str] = []
        self.anchor_path: str | None = None
        self.settings_win: tk.Toplevel | None = None
        self.reorder_win: tk.Toplevel | None = None
        # Cache der bereits gerenderten FileTiles, keyed by file_path.
        # Verhindert, dass bei jeder Selektion und nach jeder KI-Datei das
        # ganze Raster neu gerendert (= alle PDFs neu geöffnet) wird.
        self._tile_cache: dict[str, FileTile] = {}
        # Aktuelle Spaltenzahl im Datei-Raster. Wird dynamisch aus der
        # Canvas-Breite ermittelt; Default 4 für den Initial-Layout, bevor
        # das erste <Configure>-Event gefeuert hat.
        self._current_cols: int = 4

        # Settings laden BEVOR wir die Geometry setzen, damit eine
        # gespeicherte Fenster-Position vor dem Initial-Render greift.
        self.api_settings: dict[str, Any] = self.load_settings()
        self._restore_window_geometry()
        apply_icon(self)
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

        # --- Header ---
        header = tk.Frame(self, bg="white", pady=10, padx=20)
        header.pack(fill="x")
        tk.Label(header, text="MA-PDF Gateway", font=("Segoe UI", 14, "bold"), bg="white").pack(side="left")
        tk.Label(header, text=f"v{__version__}", font=("Segoe UI", 9), bg="white", fg="#888").pack(side="left", padx=(8, 0), pady=(6, 0))
        # Erscheint nur, wenn eine neue Version gefunden wurde.
        self.update_info: version_check.UpdateInfo | None = None
        self.btn_update = tk.Button(
            header, font=("Segoe UI", 9, "bold"), bg="#28a745", fg="white", bd=0,
            relief="flat", cursor="hand2", padx=10, pady=2,
            activebackground="#218838", activeforeground="white",
            command=self.install_update,
        )
        self.status_lbl = tk.Label(header, text="Bereit", font=("Segoe UI", 9), bg="white", fg="#666")
        self.status_lbl.pack(side="right", padx=(5, 0))
        self.spinner = LoadingSpinner(header)
        self.spinner.pack(side="right")

        # --- Hauptbereich (Drop-Target + Datei-Raster) ---
        self.container = tk.Frame(self, bg="#f5f5f5")
        self.container.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(self.container, bg="#f5f5f5", highlightthickness=0)
        self.sb = tk.Scrollbar(self.container, orient="vertical", command=self.canvas.yview)
        self.scroll_frame = tk.Frame(self.canvas, bg="#f5f5f5")
        self.canvas.create_window((0, 0), window=self.scroll_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=self.sb.set)
        self.canvas.pack(side="left", fill="both", expand=True, padx=20, pady=10)
        self.sb.pack(side="right", fill="y")
        self.scroll_frame.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))

        self.canvas.bind("<Enter>", lambda _: self.canvas.bind_all("<MouseWheel>", self._on_main_mousewheel))
        self.canvas.bind("<Leave>", lambda _: self.canvas.unbind_all("<MouseWheel>"))

        self.canvas.bind("<Button-1>", lambda e: self.deselect_all())
        # Spaltenzahl an die aktuelle Canvas-Breite koppeln: bei jedem
        # Resize wird neu berechnet, wie viele TILE_W-breite Kacheln
        # nebeneinander passen. Verhindert, dass bei maximiertem Fenster
        # nur 4 Spalten genutzt werden, obwohl Platz für 8 oder 10 wäre.
        self.canvas.bind("<Configure>", self._on_canvas_resize, add="+")
        self.drop_target_register(DND_FILES)
        self.dnd_bind("<<Drop>>", self.handle_drop)
        # Visueller DnD-Hover: Border-Farbe der Drop-Area wechselt während des Drags
        self.dnd_bind("<<DropEnter>>", self._on_drop_enter)
        self.dnd_bind("<<DropLeave>>", self._on_drop_leave)

        self.drop_hint = tk.Label(
            self.canvas,
            text="Bitte ziehen Sie Ihre Dateien\nper Drag & Drop in dieses Fenster.",
            font=("Segoe UI", 12, "italic"), bg="#f5f5f5", fg="#aaa",
        )
        self.drop_hint.place(relx=0.5, rely=0.5, anchor="center")

        # --- Status-Bar (zwischen Drop-Area und Footer) ---
        self._build_status_bar()

        # --- Footer mit Aktions-Buttons ---
        footer = tk.Frame(self, bg="white", pady=10, bd=1, relief="raised")
        footer.pack(fill="x", side="bottom")

        btn_settings = tk.Button(
            footer, text="⚙", font=("Segoe UI", 16), bg="white", fg="#333",
            bd=0, relief="flat", cursor="hand2", padx=12,
            activebackground="#e2e6ea", activeforeground="#333",
            command=self.open_settings,
        )
        btn_settings.pack(side="left")
        ToolTip(btn_settings, lambda: "Einstellungen öffnen (Strg+,)")

        self.lbl_copy = tk.Label(footer, text="MA-Multiservice.de | ©2026", font=("Segoe UI", 8), bg="white", fg="#888", cursor="hand2", padx=12)
        self.lbl_copy.pack(side="right")
        self.lbl_copy.bind("<Button-1>", lambda e: webbrowser.open("https://ma-multiservice.de"))

        btn_box = tk.Frame(footer, bg="white")
        btn_box.pack(side="left", expand=True)

        self.btn_buendeln = tk.Button(btn_box, text="🔗 Bündeln", font=("Segoe UI", 10, "bold"), width=12, bd=0, relief="flat", command=self.merge_files)
        self.btn_buendeln.pack(side="left", padx=5)
        DisabledToolTip(self.btn_buendeln, lambda: "Mindestens 2 Dateien benötigt")
        ToolTip(self.btn_buendeln, self._buendeln_tooltip_text)

        self.btn_ki = tk.Button(btn_box, text="🪄 KI-Analyse", font=("Segoe UI", 10, "bold"), width=12, bd=0, relief="flat", command=self.start_batch_ai)
        self.btn_ki.pack(side="left", padx=5)
        DisabledToolTip(self.btn_ki, self._ki_disabled_text)
        ToolTip(self.btn_ki, self._ki_tooltip_text)

        self.btn_save = tk.Button(btn_box, text="💾 Speichern", font=("Segoe UI", 10, "bold"), width=12, bd=0, relief="flat", command=self.save_locally)
        self.btn_save.pack(side="left", padx=5)
        DisabledToolTip(self.btn_save, lambda: "Keine Datei vorhanden")
        ToolTip(self.btn_save, lambda: "Dokument(e) lokal als PDF speichern (Strg+S)")

        self.btn_send = tk.Button(btn_box, text="📤 Senden", font=("Segoe UI", 10, "bold"), width=12, bd=0, relief="flat", command=self.process_upload)
        self.btn_send.pack(side="left", padx=5)
        DisabledToolTip(self.btn_send, self.get_send_tooltip_text)
        ToolTip(self.btn_send, lambda: "An Paperless senden (Strg+Enter)")

        # --- Globale Shortcuts ---
        self._install_shortcuts()

        self.update_button_states()

        # --- Was ist neu? + Update-Check beim Start ---
        self.after(400, self._post_startup)

    # ------------------------------------------------------------------ Tooltips/State
    def get_send_tooltip_text(self) -> str:
        if not self.file_data_list:
            return "Keine Datei vorhanden"
        if not self.api_settings.get("url") or not self.api_settings.get("token"):
            return "Paperless Zugangsdaten fehlen"
        return ""

    def _uses_ollama(self) -> bool:
        return self.api_settings.get("ai_provider") == ai.PROVIDER_OLLAMA

    def _ollama_model(self) -> str:
        return str(self.api_settings.get("ollama_model", "")).strip() or ai.OLLAMA_DEFAULT_MODEL

    def _ki_disabled_text(self) -> str:
        if not self._uses_ollama() and not self.api_settings.get("api_key"):
            return "API-Key fehlt (siehe Einstellungen)"
        return "Keine Datei vorhanden"

    def _ki_tooltip_text(self) -> str:
        if str(self.btn_ki["state"]) == tk.DISABLED:
            return ""
        where = "lokal mit Ollama" if self._uses_ollama() else "mit Google Gemini"
        return f"KI-Klassifizierung aller Dateien (Kategorie, Datum, Aussteller) – {where}"

    def _buendeln_tooltip_text(self) -> str:
        sel_count = len([d for d in self.file_data_list if d["path"] in self.selected_paths])
        n = sel_count if sel_count >= 2 else len(self.file_data_list)
        if n >= 2:
            return f"{n} Dokumente zu einem PDF bündeln (Strg+B)"
        return "Mindestens 2 Dokumente bündeln (Strg+B)"

    # ------------------------------------------------------------------ Status-Bar
    def _build_status_bar(self) -> None:
        """Schmale Statusleiste zwischen Drop-Area und Footer.
        Links Datei-Statistik, Mitte aktuelle Aktion, Rechts Paperless-Status."""
        bar = tk.Frame(self, bg="#eef0f3", pady=4, padx=10, bd=1, relief="flat")
        bar.pack(fill="x", side="bottom")

        self.lbl_status_files = tk.Label(
            bar, text="0 Dateien", font=("Segoe UI", 9),
            bg="#eef0f3", fg="#444", anchor="w",
        )
        self.lbl_status_files.pack(side="left")

        self.lbl_status_action = tk.Label(
            bar, text="Bereit", font=("Segoe UI", 9, "italic"),
            bg="#eef0f3", fg="#666",
        )
        self.lbl_status_action.pack(side="left", padx=20)

        self.lbl_status_paperless = tk.Label(
            bar, text="", font=("Segoe UI", 9),
            bg="#eef0f3", fg="#444", anchor="e",
        )
        self.lbl_status_paperless.pack(side="right")

    def _refresh_status_bar(self) -> None:
        total = len(self.file_data_list)
        sel = len([d for d in self.file_data_list if d["path"] in self.selected_paths])
        if total == 0:
            files_txt = "Keine Dateien"
        elif sel > 0 and sel < total:
            files_txt = f"{total} Dateien · {sel} ausgewählt"
        else:
            files_txt = f"{total} Datei" + ("en" if total != 1 else "")
        self.lbl_status_files.config(text=files_txt)

        url = self.api_settings.get("url", "")
        token = self.api_settings.get("token", "")
        if url and token:
            host = url.replace("https://", "").replace("http://", "").rstrip("/")
            if len(host) > 38:
                host = host[:35] + "…"
            self.lbl_status_paperless.config(text=f"🟢 Paperless: {host}", fg="#198754")
        else:
            self.lbl_status_paperless.config(text="🔴 Paperless nicht konfiguriert", fg="#a0322f")

    def _set_status_action(self, text: str, color: str = "#666") -> None:
        if hasattr(self, "lbl_status_action"):
            self.lbl_status_action.config(text=text, fg=color)

    # ------------------------------------------------------------------ DnD-Hover
    # Hintergrund-Farben für die drei Layer, die beim Drag-Over umgeschaltet
    # werden müssen: Canvas, das via create_window eingebettete scroll_frame
    # (in dem die FileTiles als Grid sitzen) UND das drop_hint-Label. Wenn
    # man einen der drei vergisst, sieht der Nutzer beim Drag-Over ein
    # graues Rechteck auf blauer Fläche (= ehemaliger Grid-Slot einer
    # gelöschten FileTile, den Tk in seiner Layout-Größe behält).
    _BG_IDLE = "#f5f5f5"
    _BG_DRAG = "#dbeeff"

    def _on_drop_enter(self, _event: tk.Event) -> str:
        self._apply_drop_bg(self._BG_DRAG, "#0078d7")
        self._set_status_action("Datei wird abgelegt …", "#0078d7")
        return "copy"

    def _on_drop_leave(self, _event: tk.Event) -> None:
        self._reset_drop_visual()

    def _reset_drop_visual(self) -> None:
        """Setzt Canvas-/Frame-/Hint-Farben zurück auf den Ruhe-Zustand.

        Hintergrund: ``tkinterdnd2`` feuert ``<<DropLeave>>`` NICHT, wenn die
        Datei tatsächlich gedroppt wurde (nur, wenn sie wieder rausgezogen
        wird). Ohne expliziten Reset bleibt der blaue Drag-Over-Hintergrund
        nach dem Drop hängen.
        """
        self._apply_drop_bg(self._BG_IDLE, "#aaa")
        self._set_status_action("Bereit")

    def _apply_drop_bg(self, bg: str, hint_fg: str) -> None:
        """Schaltet die Drop-Area-Farbe auf allen sichtbaren Layern um.

        Wichtig: ``scroll_frame`` muss mit eingefärbt werden. Es ist via
        ``canvas.create_window`` in die Canvas eingebettet, hat seine eigene
        ``bg``-Property und schwimmt als eigenes Layer über der Canvas-Fläche.
        Wenn nach dem Löschen einer FileTile ein leerer Grid-Slot in seiner
        Layout-Größe stehen bleibt (Tk verkleinert Grid-Container nicht
        zuverlässig nach `destroy`), schimmert dieser Slot ohne Mit-Färbung
        als „weißes Loch“ auf der blauen Canvas durch.
        """
        self.canvas.configure(bg=bg)
        self.scroll_frame.configure(bg=bg)
        self.drop_hint.configure(bg=bg, fg=hint_fg)

    # ------------------------------------------------------------------ Shortcuts
    def _install_shortcuts(self) -> None:
        """Globale Tastatur-Shortcuts. Auf Top-Level gebunden, damit sie
        auch greifen, wenn ein Eingabefeld in einer Kachel den Fokus hat
        (für die meisten Shortcuts unproblematisch, weil sie modifier-
        basiert sind und nicht mit Entry-Eingaben konkurrieren)."""

        def _wrap(callable_: Callable[[], None]) -> Callable[[tk.Event], str]:
            def handler(_e: tk.Event) -> str:
                try:
                    callable_()
                except Exception:
                    logger.exception("Shortcut-Handler fehlgeschlagen")
                return "break"
            return handler

        self.bind_all("<Control-s>", _wrap(self.save_locally))
        self.bind_all("<Control-S>", _wrap(self.save_locally))
        self.bind_all("<Control-Return>", _wrap(self.process_upload))
        self.bind_all("<Control-b>", _wrap(self.merge_files))
        self.bind_all("<Control-B>", _wrap(self.merge_files))
        self.bind_all("<Control-comma>", _wrap(self.open_settings))
        self.bind_all("<F1>", _wrap(lambda: show_about(self)))
        self.bind_all("<Control-a>", _wrap(self._select_all))
        self.bind_all("<Control-A>", _wrap(self._select_all))
        # Entf nur, wenn Fokus nicht in einem Entry liegt (sonst löscht es Text)
        self.bind_all("<Delete>", self._handle_delete_key)

    def _handle_delete_key(self, event: tk.Event) -> str | None:
        widget = self.focus_get()
        if isinstance(widget, (tk.Entry, tk.Text)):
            return None  # Entry-Feld bekommt seine normale Löschfunktion
        # Auswahl entfernen
        if not self.selected_paths:
            return "break"
        for p in list(self.selected_paths):
            self.remove_file(p)
        return "break"

    def _select_all(self) -> None:
        self.selected_paths = [d["path"] for d in self.file_data_list]
        if self.file_data_list:
            self.anchor_path = self.file_data_list[0]["path"]
        self.refresh_grid()

    # ------------------------------------------------------------------ Whats-New
    def _post_startup(self) -> None:
        """Nach dem ersten Idle-Tick: ggf. Release-Notes zeigen.

        show_release_notes ist nicht blockierend – das Persistieren von
        last_seen_version erledigt ``whats_new.mark_seen()`` im Schließen-
        Callback selbst.
        """
        if version_check.can_self_update():
            self.check_for_update(silent=True)
        if should_show_release_notes(self.api_settings):
            try:
                show_release_notes(self, self.api_settings)
            except Exception:
                logger.exception("Release-Notes-Dialog fehlgeschlagen")

    # ------------------------------------------------------------------ Update
    def check_for_update(self, silent: bool) -> None:
        """Fragt im Hintergrund nach einer neuen Version. ``silent`` (beim
        Start): nur den Update-Knopf zeigen, sonst nichts melden."""
        def worker() -> None:
            info: version_check.UpdateInfo | None = None
            error = ""
            try:
                info = version_check.fetch_latest()
            except version_check.UpdateError as exc:
                error = str(exc)
            except Exception:
                logger.exception("Update-Prüfung fehlgeschlagen")
                error = "Die Update-Prüfung ist fehlgeschlagen."
            self.after(0, lambda: self._on_update_checked(info, error, silent))

        threading.Thread(target=worker, daemon=True, name="update-check").start()

    def _on_update_checked(
        self, info: version_check.UpdateInfo | None, error: str, silent: bool,
    ) -> None:
        if info:
            self.update_info = info
            self.btn_update.config(text=f"⬆ Update auf {info.version}")
            self.btn_update.pack(side="left", padx=(15, 0))
            if not silent:
                self.install_update()
        elif not silent:
            if error:
                InfoDialog(self, "Update", error, is_error=True)
            else:
                InfoDialog(self, "Update", f"Version {__version__} ist aktuell.")

    def install_update(self) -> None:
        """Nach Rückfrage: Installer laden, prüfen, starten, App beenden."""
        info = self.update_info
        if info is None:
            return
        if not version_check.can_self_update():
            InfoDialog(
                self, "Update",
                f"Version {info.version} ist verfügbar. Selbst aktualisieren kann sich "
                "nur die installierte App.",
            )
            return

        message = f"Version {info.version} installieren?\n\nDas Programm wird beendet und danach neu gestartet."
        if info.notes:
            notes = info.notes if len(info.notes) <= 600 else info.notes[:600] + " …"
            message += f"\n\n{notes}"
        if self.file_data_list:
            message += (
                f"\n\nAchtung: {len(self.file_data_list)} Dokument(e) in der Liste sind noch "
                "nicht gesendet oder gespeichert und gehen dabei verloren."
            )
        confirm = ConfirmDialog(self, "Update", message, confirm_label="Jetzt aktualisieren")
        self.wait_window(confirm)
        if not confirm.result:
            return

        if self.settings_win and self.settings_win.winfo_exists():
            self.settings_win.destroy()
        progress = ProgressDialog(self, "Update wird geladen", total=100)
        progress.update_progress(0, f"Version {info.version} wird heruntergeladen …")

        def worker() -> None:
            last = [-1]

            def report(fraction: float) -> None:
                percent = int(fraction * 100)
                if percent != last[0]:
                    last[0] = percent
                    self.after(0, lambda p=percent: progress.update_progress(p))

            try:
                path = version_check.download(info, report)
                version_check.start_installer(path)
            except version_check.UpdateError as exc:
                message_ = str(exc)
                self.after(0, lambda: self._update_failed(progress, message_))
            except Exception:
                logger.exception("Update fehlgeschlagen")
                self.after(0, lambda: self._update_failed(progress, "Das Update ist fehlgeschlagen."))
            else:
                self.after(0, self.on_closing)

        threading.Thread(target=worker, daemon=True, name="update-download").start()

    def _update_failed(self, progress: ProgressDialog, message: str) -> None:
        progress.close()
        InfoDialog(
            self, "Update fehlgeschlagen", message, is_error=True,
            action_label="Log öffnen", action=self._open_log_file,
        )

    def _open_log_file(self) -> None:
        """Öffnet das gateway.log im System-Standardprogramm."""
        from .paths import LOG_FILE
        try:
            if sys.platform.startswith("win"):
                os.startfile(LOG_FILE)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                import subprocess
                subprocess.Popen(["open", LOG_FILE])
            else:
                import subprocess
                subprocess.Popen(["xdg-open", LOG_FILE])
        except Exception:
            logger.exception("Log-Datei konnte nicht geöffnet werden")

    def update_button_states(self) -> None:
        to_merge_count = len([d for d in self.file_data_list if d["path"] in self.selected_paths])
        if to_merge_count == 0:
            to_merge_count = len(self.file_data_list)
        if to_merge_count >= 2:
            self.btn_buendeln.config(state=tk.NORMAL, bg="#0078d7", fg="white", cursor="hand2", activebackground="#005a9e", activeforeground="white")
        else:
            self.btn_buendeln.config(state=tk.DISABLED, bg="#e2e6ea", fg="#aaa", cursor="arrow")

        ki_ready = self._uses_ollama() or bool(self.api_settings.get("api_key"))
        if ki_ready and len(self.file_data_list) > 0:
            self.btn_ki.config(state=tk.NORMAL, bg="#6f42c1", fg="white", cursor="hand2", activebackground="#5a32a3", activeforeground="white")
        else:
            self.btn_ki.config(state=tk.DISABLED, bg="#e2e6ea", fg="#aaa", cursor="arrow")

        if len(self.file_data_list) > 0:
            self.btn_save.config(state=tk.NORMAL, bg="#17a2b8", fg="white", cursor="hand2", activebackground="#138496", activeforeground="white")
        else:
            self.btn_save.config(state=tk.DISABLED, bg="#e2e6ea", fg="#aaa", cursor="arrow")

        if len(self.file_data_list) > 0 and self.api_settings.get("url") and self.api_settings.get("token"):
            self.btn_send.config(state=tk.NORMAL, bg="#28a745", fg="white", cursor="hand2", activebackground="#218838", activeforeground="white")
        else:
            self.btn_send.config(state=tk.DISABLED, bg="#e2e6ea", fg="#aaa", cursor="arrow")

        # Status-Bar mit aktualisieren
        if hasattr(self, "lbl_status_files"):
            self._refresh_status_bar()

    def _on_main_mousewheel(self, event: tk.Event) -> None:
        try:
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        except Exception:
            logger.debug("Mausrad-Scroll fehlgeschlagen", exc_info=True)

    def deselect_all(self) -> None:
        self.selected_paths = []
        self.anchor_path = None
        self.refresh_grid()

    def on_closing(self) -> None:
        self._persist_window_geometry()
        for f in os.listdir(TEMP_DIR):
            try:
                os.remove(os.path.join(TEMP_DIR, f))
            except Exception:
                logger.debug("Temp-Datei konnte nicht entfernt werden: %s", f, exc_info=True)
        self.destroy()

    # ------------------------------------------------------------------ Fenster-Position
    def _restore_window_geometry(self) -> None:
        """Stellt die zuletzt gespeicherte Fenster-Position wieder her.

        Reihenfolge:
          1. Geometry aus Settings, sonst 1000x670 default.
          2. Falls noch keine Geometry gespeichert (Erststart): Monitor-Mitte.
          3. Falls zuletzt maximiert: ``state('zoomed')`` als letzter Schritt.
        """
        saved_geometry = str(self.api_settings.get("window_geometry", "")).strip()
        saved_maximized = bool(self.api_settings.get("window_maximized", False))

        applied = False
        if saved_geometry:
            try:
                self.geometry(saved_geometry)
                applied = True
            except tk.TclError:
                logger.warning("Gespeicherte Fenster-Geometry ungültig (%r) – nutze Defaults", saved_geometry)

        if not applied:
            self.geometry("1000x670")
            center_window_on_screen(self)

        if saved_maximized:
            try:
                self.state("zoomed")
            except tk.TclError:
                logger.debug("Maximierter Fenster-State konnte nicht gesetzt werden", exc_info=True)

    def _persist_window_geometry(self) -> None:
        """Schreibt die aktuelle Fenster-Position/Größe in die Settings.

        Wenn das Fenster maximiert ist, wird nur das ``window_maximized``-Flag
        gespeichert (Tk liefert dann eine merkwürdige Geometry zurück, die
        nach dem Restore eine winzige Fläche wäre). Andernfalls die
        tatsächliche ``geometry()``-Antwort.
        """
        try:
            is_maximized = self.state() == "zoomed"
            self.api_settings["window_maximized"] = is_maximized
            if not is_maximized:
                self.api_settings["window_geometry"] = self.geometry()
            settings_module.save(self.api_settings)
        except Exception:
            logger.exception("Fenster-Position konnte nicht gespeichert werden")

    def _reset_window_position(self) -> None:
        """Setzt die gespeicherte Fenster-Position zurück, zentriert das
        aktuelle Fenster sofort auf dem Monitor und persistiert."""
        self.api_settings["window_geometry"] = ""
        self.api_settings["window_maximized"] = False
        try:
            self.state("normal")
        except tk.TclError:
            pass
        self.geometry("1000x670")
        center_window_on_screen(self)
        try:
            self.save_settings_file()
        except OSError:
            logger.exception("Reset der Fenster-Position konnte nicht persistiert werden")

    # ------------------------------------------------------------------ Settings
    def load_settings(self) -> dict[str, Any]:
        """Delegiert an das Settings-Modul. Credentials kommen automatisch
        aus dem Windows Credential Manager (mit Migration aus älteren
        Klartext-Settings, falls vorhanden)."""
        return settings_module.load()

    def save_settings_file(self) -> None:
        """Persistiert die aktuellen Settings. Credentials gehen in den
        Windows Credential Manager, alles andere als JSON."""
        settings_module.save(self.api_settings)

    def show_detailed_help(self, key: str) -> None:
        help_win = tk.Toplevel(self.settings_win)
        help_win.title("Hilfe")
        help_win.geometry("450x400")
        help_win.transient(self.settings_win)
        apply_icon(help_win)
        center_window(help_win, self.settings_win)
        c = tk.Frame(help_win, padx=20, pady=20)
        c.pack(fill="both", expand=True)
        if key == "url":
            tk.Label(c, text="Paperless URL", font=("Segoe UI", 11, "bold")).pack(anchor="w")
            tk.Label(c, text="Hier tragen Sie die URL Ihrer Paperless-Installation ein.", justify="left", wraplength=400).pack(pady=10, anchor="w")
        elif key == "token":
            tk.Label(c, text="Wo finden Sie Ihren Paperless-Token?", font=("Segoe UI", 11, "bold")).pack(anchor="w")
            instr = (
                "1. Öffnen Sie Ihre Paperless Adresse im Webbrowser\n"
                "2. Oben rechts auf Ihren Namen klicken\n"
                "3. Dann 'Mein Profil' auswählen\n"
                "4. API-Authentifizierungstoken kopieren"
            )
            tk.Label(c, text=instr, justify="left", font=("Segoe UI", 10)).pack(pady=10, anchor="w")
        elif key == "api_key":
            tk.Label(c, text="Gemini API Key", font=("Segoe UI", 11, "bold")).pack(anchor="w")
            tk.Label(
                c,
                text=(
                    "Sie benötigen einen Gemini API-Key zur KI-Analyse Ihrer Dokumente. "
                    "Diesen können Sie sich unter der untenstehenden Adresse besorgen "
                    "und hier hinein kopieren."
                ),
                justify="left", wraplength=400,
            ).pack(pady=10, anchor="w")
            tk.Button(
                c, text="Key hier erstellen: aistudio.google.com",
                fg="blue", cursor="hand2", bd=0,
                command=lambda: webbrowser.open("https://aistudio.google.com/app/apikey"),
            ).pack(anchor="w", pady=5)
        elif key == "ai_provider":
            tk.Label(c, text="KI-Analyse", font=("Segoe UI", 11, "bold")).pack(anchor="w")
            tk.Label(
                c,
                text=(
                    "Lokal (Ollama): Die Analyse läuft auf diesem PC, kein Dokument verlässt "
                    "den Rechner und es ist kein API-Schlüssel nötig. Dafür muss Ollama "
                    "installiert und gestartet sein, am besten mit einer starken Grafikkarte.\n\n"
                    "Gemini: Das Deckblatt wird zur Analyse an Google gesendet. Dafür ist ein "
                    "API-Schlüssel nötig."
                ),
                justify="left", wraplength=400,
            ).pack(pady=10, anchor="w")
        elif key == "ollama_model":
            tk.Label(c, text="Ollama-Modell", font=("Segoe UI", 11, "bold")).pack(anchor="w")
            tk.Label(
                c,
                text=(
                    "Name des installierten Modells. Es muss Bilder lesen können. "
                    f"Vorgabe: {ai.OLLAMA_DEFAULT_MODEL}\n\n"
                    f"Installieren mit:  ollama pull {ai.OLLAMA_DEFAULT_MODEL}"
                ),
                justify="left", wraplength=400,
            ).pack(pady=10, anchor="w")
            tk.Button(
                c, text="Ollama herunterladen: ollama.com",
                fg="blue", cursor="hand2", bd=0,
                command=lambda: webbrowser.open("https://ollama.com/download"),
            ).pack(anchor="w", pady=5)
        elif key == "model":
            tk.Label(c, text="KI-Modell", font=("Segoe UI", 11, "bold")).pack(anchor="w")
            tk.Label(
                c,
                text=(
                    "Dies ist die Bezeichnung des verwendeten KI-Modells. Bitte ändern "
                    "Sie diesen Wert nicht, außer die Modellbezeichnung sollte sich "
                    "zukünftig seitens der Google API ändern."
                ),
                justify="left", wraplength=400,
            ).pack(pady=10, anchor="w")
        tk.Button(
            c, text="Schließen", bg="#e2e6ea", fg="#333",
            font=("Segoe UI", 10, "bold"), bd=0, relief="flat", cursor="hand2",
            activebackground="#dae0e5", command=help_win.destroy, pady=5, padx=15,
        ).pack(side="bottom", pady=10)

    def open_settings(self) -> None:
        if self.settings_win and self.settings_win.winfo_exists():
            self.settings_win.lift()
            return

        self.settings_win = tk.Toplevel(self)
        self.settings_win.title("Einstellungen")
        # Keine feste Größe: die Höhe richtet sich nach den sichtbaren Feldern
        # (lokal/Gemini) und der Windows-Skalierung.
        self.settings_win.minsize(440, 0)
        self.settings_win.transient(self)
        apply_icon(self.settings_win)
        self.settings_win.bind("<Escape>", lambda _e: self.settings_win.destroy())

        entries: dict[str, tk.Entry] = {}

        def add_field(parent: tk.Misc, key: str, label: str) -> None:
            f = tk.Frame(parent)
            f.pack(fill="x", padx=15, pady=(8, 0))
            lbl_f = tk.Frame(f)
            lbl_f.pack(side="left")
            tk.Label(lbl_f, text=label, font=("Segoe UI", 9, "bold")).pack(side="left")
            h = tk.Label(lbl_f, text=" [?]", fg="blue", cursor="hand2", font=("Segoe UI", 8, "bold"))
            h.pack(side="left")
            h.bind("<Button-1>", lambda _e: self.show_detailed_help(key))
            ent = tk.Entry(parent)
            ent.insert(0, self.api_settings.get(key, ""))
            ent.pack(fill="x", padx=15)
            entries[key] = ent

        add_field(self.settings_win, "url", "Paperless URL:")
        add_field(self.settings_win, "token", "persönlicher Paperless-Token:")

        provider_var = tk.StringVar(
            value=ai.PROVIDER_OLLAMA if self._uses_ollama() else ai.PROVIDER_GEMINI,
        )
        prov_f = tk.Frame(self.settings_win)
        prov_f.pack(fill="x", padx=15, pady=(8, 0))
        tk.Label(prov_f, text="KI-Analyse:", font=("Segoe UI", 9, "bold")).pack(side="left")
        prov_help = tk.Label(prov_f, text=" [?]", fg="blue", cursor="hand2", font=("Segoe UI", 8, "bold"))
        prov_help.pack(side="left")
        prov_help.bind("<Button-1>", lambda _e: self.show_detailed_help("ai_provider"))

        ai_box = tk.Frame(self.settings_win)
        ollama_f = tk.Frame(ai_box)
        gemini_f = tk.Frame(ai_box)
        add_field(ollama_f, "ollama_model", "Ollama-Modell:")
        add_field(gemini_f, "api_key", "Gemini API Key:")
        add_field(gemini_f, "model", "KI-Modell:")

        def show_provider_fields() -> None:
            ollama_f.pack_forget()
            gemini_f.pack_forget()
            active = ollama_f if provider_var.get() == ai.PROVIDER_OLLAMA else gemini_f
            active.pack(fill="x")

        for value, text in ((ai.PROVIDER_OLLAMA, "Lokal (Ollama)"), (ai.PROVIDER_GEMINI, "Gemini")):
            tk.Radiobutton(
                prov_f, text=text, value=value, variable=provider_var,
                command=show_provider_fields, font=("Segoe UI", 9), cursor="hand2",
            ).pack(side="left", padx=(10, 0))
        ai_box.pack(fill="x")
        show_provider_fields()

        self.auto_opt_var = tk.BooleanVar(value=self.api_settings.get("auto_optimize", True))
        tk.Checkbutton(
            self.settings_win, text="Automatische Bildoptimierung (Anti-Grauschleier)",
            variable=self.auto_opt_var, font=("Segoe UI", 9, "bold"),
            bg="white", cursor="hand2",
        ).pack(side="top", anchor="w", padx=15, pady=(15, 5))

        slider_f = tk.Frame(self.settings_win, bg="white")
        slider_f.pack(fill="x", padx=15, pady=(0, 15))
        tk.Label(slider_f, text="Intensität der Bildoptimierung:", font=("Segoe UI", 9), bg="white").pack(side="left")
        self.opt_slider = tk.Scale(slider_f, from_=0, to=100, orient=tk.HORIZONTAL, bg="white", bd=0, highlightthickness=0)
        self.opt_slider.set(self.api_settings.get("opt_intensity", 60))
        self.opt_slider.pack(side="right", fill="x", expand=True, padx=(10, 0))

        qual_f = tk.Frame(self.settings_win, bg="white")
        qual_f.pack(fill="x", padx=15, pady=(0, 15))
        tk.Label(qual_f, text="Kompressionsrate (Dateigröße vs. Bildqualität):", font=("Segoe UI", 9), bg="white").pack(side="left")
        self.qual_slider = tk.Scale(qual_f, from_=10, to=100, orient=tk.HORIZONTAL, bg="white", bd=0, highlightthickness=0)
        self.qual_slider.set(self.api_settings.get("jpeg_quality", 75))
        self.qual_slider.pack(side="right", fill="x", expand=True, padx=(10, 0))

        # Fenster-Position: Reset-Button (Position/Größe werden beim Schließen
        # automatisch gespeichert; dieser Knopf bringt das Fenster wieder
        # zurück auf den Default 1000x670 in der Monitor-Mitte).
        tk.Frame(self.settings_win, height=1, bg="#ddd").pack(fill="x", padx=15, pady=(5, 10))
        win_f = tk.Frame(self.settings_win, bg="white")
        win_f.pack(fill="x", padx=15, pady=(0, 5))
        tk.Label(
            win_f, text="Fenster-Position wird automatisch gespeichert.",
            font=("Segoe UI", 9), bg="white", fg="#444",
        ).pack(side="left")
        tk.Button(
            win_f, text="Zurücksetzen", command=self._reset_window_position,
            font=("Segoe UI", 9), bg="#e2e6ea", fg="#333", bd=0, relief="flat",
            cursor="hand2", padx=10,
            activebackground="#dae0e5", activeforeground="#333",
        ).pack(side="right")

        upd_f = tk.Frame(self.settings_win, bg="white")
        upd_f.pack(fill="x", padx=15, pady=(5, 0))
        tk.Label(
            upd_f, text=f"Installierte Version: {__version__}",
            font=("Segoe UI", 9), bg="white", fg="#444",
        ).pack(side="left")
        tk.Button(
            upd_f, text="Nach Updates suchen", command=lambda: self.check_for_update(silent=False),
            font=("Segoe UI", 9), bg="#e2e6ea", fg="#333", bd=0, relief="flat",
            cursor="hand2", padx=10,
            activebackground="#dae0e5", activeforeground="#333",
        ).pack(side="right")

        def save() -> None:
            for k, e in entries.items():
                self.api_settings[k] = e.get()
            self.api_settings["ai_provider"] = provider_var.get()
            self.api_settings["ollama_model"] = (
                self.api_settings["ollama_model"].strip() or ai.OLLAMA_DEFAULT_MODEL
            )
            self.api_settings["auto_optimize"] = self.auto_opt_var.get()
            self.api_settings["opt_intensity"] = self.opt_slider.get()
            self.api_settings["jpeg_quality"] = self.qual_slider.get()
            try:
                self.save_settings_file()
            except OSError:
                logger.exception("Settings konnten nicht gespeichert werden")
                InfoDialog(self, "Fehler", "Einstellungen konnten nicht gespeichert werden.", True)
                return
            self.update_button_states()
            self.settings_win.destroy()

        tk.Button(
            self.settings_win, text="Speichern", bg="#0078d7", fg="white",
            font=("Segoe UI", 10, "bold"), bd=0, relief="flat", cursor="hand2",
            activebackground="#005a9e", activeforeground="white",
            command=save, padx=20, pady=5,
        ).pack(pady=15)
        center_window(self.settings_win, self)

    # ------------------------------------------------------------------ Drop / KI
    def handle_drop(self, event: tk.Event) -> None:
        invalid_files: list[str] = []
        qual = int(self.api_settings.get("jpeg_quality", 75))

        for f in self.tk.splitlist(event.data):
            p = f.strip("{}")
            name, ext_with_dot = os.path.splitext(os.path.basename(p))
            ext = ext_with_dot.lower().lstrip(".")

            temp_raw = os.path.join(TEMP_DIR, f"Raw_{uuid.uuid4().hex[:6]}.pdf")
            temp_norm = os.path.join(TEMP_DIR, f"Norm_{uuid.uuid4().hex[:6]}.pdf")

            try:
                if ext == "txt":
                    convert_text_to_pdf(p, temp_raw)
                    normalize_pdf_to_a4(temp_raw, temp_norm)
                    self.file_data_list.append({"path": temp_norm, "suggested_name": name, "cat": CATEGORIES[0], "page_metadata": [name], "enhanced_pages": {}})
                elif ext in ("jpg", "jpeg", "png"):
                    comp_bytes = get_compressed_pdf_bytes(p, quality=qual)
                    with open(temp_raw, "wb") as f_out:
                        f_out.write(comp_bytes)
                    normalize_pdf_to_a4(temp_raw, temp_norm)
                    self.file_data_list.append({"path": temp_norm, "suggested_name": name, "cat": CATEGORIES[0], "page_metadata": [name], "enhanced_pages": {}})
                elif ext == "pdf":
                    normalize_pdf_to_a4(p, temp_norm)
                    self.file_data_list.append({"path": temp_norm, "suggested_name": name, "cat": CATEGORIES[0], "page_metadata": [name], "enhanced_pages": {}})
                else:
                    invalid_files.append(os.path.basename(p))
                    continue
            except Exception:
                logger.exception("Datei konnte nicht importiert werden: %s", p)
                invalid_files.append(os.path.basename(p))
            finally:
                if os.path.exists(temp_raw):
                    try:
                        os.remove(temp_raw)
                    except OSError:
                        logger.debug("Temp-Rohdatei konnte nicht entfernt werden: %s", temp_raw, exc_info=True)

        # Drop-Visual zurücksetzen – tkinterdnd2 feuert <<DropLeave>> nach
        # einem erfolgreichen Drop nicht, deshalb müssen wir das hier manuell
        # tun. Ohne diesen Reset bleibt der blaue Hintergrund hängen.
        self._reset_drop_visual()

        if invalid_files:
            InfoDialog(
                self, "Fehler/Format",
                f"Nicht unterstützt:\n{', '.join(invalid_files)}\nErlaubt: pdf, jpg, jpeg, png, txt",
                True,
            )
        self.refresh_grid()

    def start_batch_ai(self) -> None:
        if not self.file_data_list:
            return
        if not self._uses_ollama() and not self.api_settings.get("api_key"):
            InfoDialog(
                self, "Gemini API-Key fehlt",
                "Für die KI-Analyse mit Gemini wird ein API-Key benötigt.\n"
                "Du kannst ihn in den Einstellungen hinterlegen oder auf "
                "„Lokal (Ollama)“ umstellen.",
                is_error=True,
                action_label="Einstellungen öffnen",
                action=self.open_settings,
            )
            return

        self.status_lbl.config(text="KI arbeitet...", fg="#6f42c1")
        self._set_status_action("KI-Analyse läuft …", "#6f42c1")
        self.spinner.start()

        total = len(self.file_data_list)
        progress = ProgressDialog(self, "KI-Analyse läuft", total=total)
        threading.Thread(target=self.run_batch_ai, args=(progress,), daemon=True).start()

    def run_batch_ai(self, progress: ProgressDialog) -> None:
        """Worker-Thread: analysiert das Deckblatt jeder Datei. UI-Updates
        ausschließlich über ``self.after(0, ...)``."""
        use_ollama = self._uses_ollama()
        error: tuple[str, str] | None = None  # (Titel, Meldung)
        failed = 0
        last_ollama_error = ""
        try:
            if use_ollama:
                model = self._ollama_model()
                ai.check_ollama(model)
            else:
                model = self.api_settings["model"]
                client = ai.create_gemini_client(self.api_settings["api_key"])

            for idx, data in enumerate(self.file_data_list, start=1):
                short_name = os.path.basename(data.get("path", ""))[:60]
                label = f"Datei {idx}: {short_name}"
                if use_ollama and idx == 1:
                    label += "\nDas Modell wird geladen, das dauert beim ersten Mal etwas."
                self.after(0, lambda i=idx, t=label: progress.update_progress(i - 1, t))
                try:
                    with fitz.open(data["path"]) as doc:
                        pix = doc.load_page(0).get_pixmap(matrix=fitz.Matrix(EDIT_RENDER_ZOOM, EDIT_RENDER_ZOOM))
                        img_bytes = pix.tobytes("jpeg")

                    if use_ollama:
                        res = ai.analyze_ollama(img_bytes, model)
                    else:
                        res = ai.analyze_gemini(client, img_bytes, model)
                    parsed = ai.parse_result(res)
                    if parsed:
                        data["cat"], data["suggested_name"] = parsed
                    self.after(0, self.refresh_grid)
                except ai.OllamaError as exc:
                    if exc.fatal:
                        raise
                    failed += 1
                    last_ollama_error = str(exc)
                    logger.exception("KI-Analyse für Datei fehlgeschlagen: %s", data.get("path"))
                except Exception:
                    logger.exception("KI-Analyse für Datei fehlgeschlagen: %s", data.get("path"))
                self.after(0, lambda i=idx: progress.update_progress(i))
            if failed:
                error = (
                    "KI-Analyse unvollständig",
                    f"{failed} Datei(en) konnten nicht analysiert werden.\n\n{last_ollama_error}",
                )
        except ai.OllamaError as exc:
            logger.warning("Ollama: %s", exc, exc_info=True)
            error = ("Ollama", str(exc))
        except Exception:
            logger.exception("KI-Client konnte nicht initialisiert werden")
            error = (
                "KI-Fehler",
                "Der Gemini API-Key wurde nicht akzeptiert oder das Modell ist nicht erreichbar.\n"
                "Bitte Key in den Einstellungen prüfen.",
            )
        self.after(0, progress.close)
        self.after(0, self.spinner.stop)
        self.after(0, lambda: self.status_lbl.config(text="Bereit", fg="#666"))
        self.after(0, lambda: self._set_status_action("Bereit"))
        if error:
            # Erst nach progress.close, damit der Meldungsdialog den Fokus behält.
            title, message = error
            self.after(0, lambda: InfoDialog(
                self, title, message,
                is_error=True,
                action_label="Einstellungen öffnen",
                action=self.open_settings,
            ))

    # ------------------------------------------------------------------ Bündeln / Listenverwaltung
    def merge_files(self) -> None:
        to_merge = [d for d in self.file_data_list if d["path"] in self.selected_paths]
        if not to_merge:
            to_merge = self.file_data_list
        if len(to_merge) < 2:
            return
        try:
            out = fitz.open()
            merged_metadata: list[str] = []
            merged_enhanced: dict[int, bool] = {}
            page_offset = 0
            for d in to_merge:
                with fitz.open(d["path"]) as s:
                    out.insert_pdf(s)
                    merged_metadata.extend(d.get("page_metadata", ["Scan"] * len(s)))
                    old_enh = d.get("enhanced_pages", {})
                    for k, v in old_enh.items():
                        merged_enhanced[page_offset + int(k)] = v
                    page_offset += len(s)

            ts = datetime.now().strftime("%d%m%y_%H%M%S")
            new_p = os.path.join(TEMP_DIR, f"BUNDLE_{ts}.pdf")
            out.save(new_p, garbage=4, deflate=True)
            out.close()
            s_name = sanitize_filename(f"BUENDEL_{ts}")

            self.file_data_list = [d for d in self.file_data_list if d not in to_merge]
            self.file_data_list.append({
                "path": new_p, "suggested_name": s_name, "cat": CATEGORIES[0],
                "page_metadata": merged_metadata, "enhanced_pages": merged_enhanced,
            })
            self.selected_paths = [new_p]
            self.anchor_path = new_p
            self.refresh_grid()
        except Exception:
            logger.exception("Bündeln fehlgeschlagen")
            InfoDialog(self, "Fehler", "Die Dateien konnten nicht gebündelt werden.", True)

    # ------------------------------------------------------------------ Spalten-Layout
    def _compute_columns(self, canvas_width: int | None = None) -> int:
        """Berechnet die Anzahl Tile-Spalten, die in die aktuelle Canvas-
        Breite passen.

        Slot-Breite = echte Tile-Breite (gemessen ~170 px: TILE_W + Tile-
        interner padx/highlightthickness) + 2×15 px Grid-Padding + 10 px
        DPI-/Rundungs-Reserve = 210 px. Lieber eine Spalte weniger als ein
        rechts angeschnittenes Tile.
        """
        if canvas_width is None:
            canvas_width = self.canvas.winfo_width()
        # Während Bootstrapping ist winfo_width 1 -> Fallback auf 4 Spalten.
        if canvas_width < 50:
            return 4
        tile_slot_w = TILE_W + 50  # 150 + 50 = 200 (echte Messung: Tile 170 + 30 grid-padx)
        return max(1, int(canvas_width // tile_slot_w))

    def _on_canvas_resize(self, event: tk.Event) -> None:
        """Re-Layout des Datei-Rasters bei geänderter Canvas-Breite."""
        new_cols = self._compute_columns(event.width)
        if new_cols == self._current_cols:
            return
        self._current_cols = new_cols
        # Nur die bereits gecachten Tiles neu griden – die Tile-Inhalte
        # selbst (PDF-Vorschau, Entry, Combobox) bleiben unverändert.
        for i, d in enumerate(self.file_data_list):
            tile = self._tile_cache.get(d["path"])
            if tile is not None:
                tile.grid_configure(row=i // new_cols, column=i % new_cols)
        # scrollregion frisch berechnen, weil sich die Höhe ändert
        self.scroll_frame.update_idletasks()
        self.canvas.configure(scrollregion=self.canvas.bbox("all") or (0, 0, 0, 0))

    def refresh_grid(self) -> None:
        """Aktualisiert das Datei-Raster.

        Performance-Optimierung: wenn sich die Liste der Pfade (Inhalt UND
        Reihenfolge) nicht geändert hat, werden die existierenden Tiles
        wiederverwendet – nur Border-Farbe und Entry/Combobox-Inhalt
        synchronisieren. Vorher wurde bei jedem Klick und nach jeder
        einzelnen KI-Datei das ganze Raster neu gerendert (PDF erneut
        geöffnet, Pixmap neu berechnet) – das fiel ab ~20 Dateien als
        spürbare Latenz auf.
        """
        current_paths = [d["path"] for d in self.file_data_list]
        cached_paths = list(self._tile_cache.keys())

        if current_paths == cached_paths and current_paths:
            # Reine Selection-/Daten-Synchronisierung
            for d in self.file_data_list:
                tile = self._tile_cache[d["path"]]
                tile.set_selected(d["path"] in self.selected_paths)
                tile.sync_from_data()
            self.update_button_states()
            return

        # Struktur hat sich geändert -> komplett neu bauen
        for w in self.scroll_frame.winfo_children():
            w.destroy()
        self._tile_cache.clear()

        # Layout-Cache forcen, damit die Grid-Slot-Größen der gerade
        # zerstörten FileTiles nicht in der Frame-Geometrie nachhallen
        # (sonst bleibt nach dem Löschen einer Tile ein „Geist-Slot“
        # stehen, der beim nächsten Drag-Over als helles Rechteck im
        # blauen Drop-Bereich auftaucht).
        self.scroll_frame.update_idletasks()
        self.canvas.configure(scrollregion=self.canvas.bbox("all") or (0, 0, 0, 0))

        if not self.file_data_list:
            self.drop_hint.place(relx=0.5, rely=0.5, anchor="center")
        else:
            self.drop_hint.place_forget()

        # Spaltenzahl an die aktuelle Canvas-Breite anpassen, falls bisher
        # noch nicht geschehen (z.B. erster Drop nach App-Start).
        self._current_cols = self._compute_columns()
        cols = self._current_cols

        for i, d in enumerate(self.file_data_list):
            tile = FileTile(
                self.scroll_frame, d, d["path"] in self.selected_paths,
                self.select_file, self.remove_file, self.open_visual_editor,
                category_cb=self.apply_category,
            )
            tile.grid(row=i // cols, column=i % cols, padx=15, pady=15)
            self._tile_cache[d["path"]] = tile

        self.update_button_states()

    def apply_category(self, source_path: str, new_cat: str) -> None:
        """Von Hand gewählte Kategorie: gehört die Kachel zur aktuellen
        Auswahl, bekommen ALLE markierten Dateien die Kategorie, sonst nur
        die Datei, an der gewählt wurde."""
        if source_path in self.selected_paths:
            targets = list(self.selected_paths)
        else:
            targets = [source_path]
        for p in targets:
            tile = self._tile_cache.get(p)
            if tile is not None:
                tile.apply_category(new_cat)
        logger.info("Kategorie '%s' auf %d Datei(en) angewendet", new_cat, len(targets))

    def open_visual_editor(self, file_data: dict[str, Any]) -> None:
        if self.reorder_win and self.reorder_win.winfo_exists():
            self.reorder_win.lift()
            return

        def on_extract(p: str, orig: str) -> None:
            self.file_data_list.append({
                "path": p, "suggested_name": sanitize_filename(orig),
                "cat": CATEGORIES[0], "page_metadata": [orig], "enhanced_pages": {},
            })

        self.reorder_win = VisualReorderWindow(self, file_data, self.refresh_grid, on_extract)

    def select_file(self, p: str, event: tk.Event | None = None) -> None:
        all_p = [d["path"] for d in self.file_data_list]
        if event and (event.state & 0x0001) and self.anchor_path:
            try:
                idx1, idx2 = all_p.index(self.anchor_path), all_p.index(p)
                s, e = min(idx1, idx2), max(idx1, idx2)
                self.selected_paths = list(set(self.selected_paths) | set(all_p[s:e + 1]))
            except ValueError:
                logger.debug("Shift-Auswahl: Pfad nicht in Liste – Auswahl ignoriert", exc_info=True)
        elif event and (event.state & 0x0004):
            if p in self.selected_paths:
                self.selected_paths.remove(p)
            else:
                self.selected_paths.append(p)
                self.anchor_path = p
        else:
            self.selected_paths = [p]
            self.anchor_path = p
        self.refresh_grid()

    def remove_file(self, p: str) -> None:
        self.file_data_list = [d for d in self.file_data_list if d["path"] != p]
        if p in self.selected_paths:
            self.selected_paths.remove(p)
        if p == self.anchor_path:
            self.anchor_path = None
        self.refresh_grid()

    # ------------------------------------------------------------------ Export-Pfade
    def export_final_pdf(self, file_data_list: list[dict[str, Any]], output_path: str) -> None:
        """Dispatcher: pro Datei zuerst Smart-Export (Text-Layer behalten,
        nur übergroße Bilder downsampeln), bei Bedarf Fallback auf
        Raster-Export. Bei mehreren Dateien (Bündel) wird jede einzeln
        verarbeitet und am Ende in Original-Reihenfolge zusammengeführt.
        """
        if len(file_data_list) == 1:
            fd = file_data_list[0]
            if self._try_smart_export(fd, output_path):
                return
            self._export_raster_pdf([fd], output_path)
            return

        part_paths: list[str] = []
        try:
            for file_data in file_data_list:
                part = os.path.join(TEMP_DIR, f"Part_{uuid.uuid4().hex[:8]}.pdf")
                if not self._try_smart_export(file_data, part):
                    self._export_raster_pdf([file_data], part)
                part_paths.append(part)

            merged = fitz.open()
            try:
                for tp in part_paths:
                    with fitz.open(tp) as s:
                        merged.insert_pdf(s)
                merged.save(output_path, garbage=4, deflate=True)
            finally:
                merged.close()
        finally:
            for tp in part_paths:
                if os.path.exists(tp):
                    try:
                        os.remove(tp)
                    except OSError:
                        logger.debug("Part-Temp konnte nicht entfernt werden: %s", tp, exc_info=True)

    def _try_smart_export(self, file_data: dict[str, Any], output_path: str) -> bool:
        """Versucht, die Datei mit erhaltenem Text-Layer zu exportieren.

        Returns True bei Erfolg, False wenn Raster-Fallback nötig (kein
        Text-Layer, replace_image gescheitert, oder PDF nicht öffenbar).
        """
        src_path = file_data["path"]
        try:
            src = fitz.open(src_path)
        except Exception:
            logger.exception("Smart-Export: PDF konnte nicht geöffnet werden: %s", src_path)
            return False

        try:
            try:
                total_text = sum(len(p.get_text().strip()) for p in src)
            except Exception:
                logger.exception("Smart-Export: Text-Extraktion fehlgeschlagen")
                return False

            page_count = max(len(src), 1)
            avg_text = total_text / page_count
            if avg_text < SMART_MIN_TEXT_PER_PAGE:
                logger.info(
                    "Smart-Export skip (%s): nur %.0f Zeichen/Seite – Raster-Pfad",
                    os.path.basename(src_path), avg_text,
                )
                return False

            qual = int(self.api_settings.get("jpeg_quality", 75))
            try:
                replaced = shrink_oversized_images(src, qual)
            except UnsupportedImageError as exc:
                logger.warning(
                    "Smart-Export (%s): %s – Fallback auf Raster",
                    os.path.basename(src_path), exc,
                )
                return False
            except Exception:
                logger.exception(
                    "Smart-Export: Bild-Verkleinerung fehlgeschlagen (%s), Fallback auf Raster",
                    os.path.basename(src_path),
                )
                return False

            try:
                src.save(output_path, garbage=4, deflate=True, deflate_images=True, deflate_fonts=True)
            except TypeError:
                src.save(output_path, garbage=4, deflate=True)

            logger.info(
                "Smart-Export erfolgreich (%s): %d Bild(er) reduziert, Text-Layer erhalten",
                os.path.basename(src_path), replaced,
            )
            return True
        finally:
            try:
                src.close()
            except Exception:
                pass

    def _export_raster_pdf(self, file_data_list: list[dict[str, Any]], output_path: str) -> None:
        """Klassischer Raster-Export: jede Seite wird als JPEG bei adaptivem
        Zoom (≤ MAX_EXPORT_PIXELS) gerendert und in ein neues PDF gepackt.
        """
        jpeg_buffers: list[bytes] = []

        do_opt = self.api_settings.get("auto_optimize", True)
        opt_intensity = int(self.api_settings.get("opt_intensity", 60))
        qual = int(self.api_settings.get("jpeg_quality", 75))

        for file_data in file_data_list:
            src = fitz.open(file_data["path"])
            baked_states = file_data.get("enhanced_pages", {})

            for i in range(len(src)):
                page = src[i]

                mat = calculate_safe_matrix(page.rect)
                pix = page.get_pixmap(matrix=mat, colorspace=fitz.csRGB, alpha=False)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)

                is_baked = baked_states.get(i, False) or baked_states.get(str(i), False)
                if do_opt and not is_baked:
                    img = enhance_document_image(img, intensity=opt_intensity)

                w, h = page.rect.width, page.rect.height
                is_portrait = h >= w
                curr_w = w if is_portrait else h
                curr_h = h if is_portrait else w

                # A4-Toleranz (in PT): 585-605 x 830-850
                is_a4_size = (585 <= curr_w <= 605) and (830 <= curr_h <= 850)

                if is_a4_size:
                    target_size = (EXPORT_A4_SHORT_PX, EXPORT_A4_LONG_PX) if is_portrait \
                        else (EXPORT_A4_LONG_PX, EXPORT_A4_SHORT_PX)
                    img = img.resize(target_size, Image.LANCZOS)

                buffer = io.BytesIO()
                img.save(buffer, format="JPEG", quality=qual, optimize=True, dpi=(EXPORT_DPI, EXPORT_DPI))
                jpeg_buffers.append(buffer.getvalue())

            src.close()

        pdf_bytes = img2pdf.convert(jpeg_buffers)
        with open(output_path, "wb") as f:
            f.write(pdf_bytes)

    # ------------------------------------------------------------------ User-Aktionen
    def save_locally(self) -> None:
        to_save = [d for d in self.file_data_list if d["path"] in self.selected_paths]
        if not to_save:
            to_save = self.file_data_list
        if not to_save:
            return

        ts = datetime.now().strftime("%d%m%y_%H%M%S")
        default_name = to_save[0]["suggested_name"] if len(to_save) == 1 else sanitize_filename(f"BUENDEL_{ts}")
        target_path = filedialog.asksaveasfilename(
            defaultextension=".pdf",
            filetypes=[("PDF-Dokument", "*.pdf")],
            initialfile=default_name,
        )
        if not target_path:
            return

        apply_dialog = InfoDialog(self, "Exportiere...", "Dokument wird optimiert und gespeichert.\nBitte warten...", False, show_ok=False)
        apply_dialog.update()

        try:
            self.export_final_pdf(to_save, target_path)
            apply_dialog.destroy()
            InfoDialog(self, "Erfolg", f"Erfolgreich gespeichert:\n{os.path.basename(target_path)}")
        except Exception as e:
            logger.exception("Lokales Speichern fehlgeschlagen")
            apply_dialog.destroy()
            InfoDialog(
                self, "Speichern fehlgeschlagen",
                f"Beim Speichern ist ein Fehler aufgetreten:\n\n{e}",
                is_error=True,
                action_label="Log öffnen",
                action=self._open_log_file,
            )

    def process_upload(self) -> None:
        """Validiert, bestätigt, startet dann den Upload im Worker-Thread.
        Vorher lief der ganze Loop im UI-Thread und fror das Fenster ein,
        sobald die Datenmenge größer wurde."""
        if not self.api_settings["url"] or not self.api_settings["token"]:
            InfoDialog(
                self, "Paperless nicht konfiguriert",
                "URL und/oder Token fehlen.\nBitte zuerst in den Einstellungen hinterlegen.",
                is_error=True,
                action_label="Einstellungen öffnen",
                action=self.open_settings,
            )
            return
        if not self.file_data_list:
            return

        # Bestätigungs-Dialog vor dem Senden
        host = self.api_settings["url"].replace("https://", "").replace("http://", "").rstrip("/")
        n = len(self.file_data_list)
        confirm = ConfirmDialog(
            self, "An Paperless senden?",
            f"{n} Dokument" + ("e werden" if n != 1 else " wird") + f" an\n{host}\nübertragen.\n\nFortfahren?",
            confirm_label="📤 Senden",
        )
        self.wait_window(confirm)
        if not confirm.result:
            return

        # Snapshot der Daten in stabiler Reihenfolge. file_data_list ist die
        # Source of Truth – ent_name/cat werden live via FileTile.update_data
        # in die file_data-Dicts gespiegelt.
        snapshot: list[dict[str, Any]] = list(self.file_data_list)
        total = len(snapshot)
        progress = ProgressDialog(self, "An Paperless senden", total=total)
        self._set_status_action("Sende an Paperless …", "#198754")

        url = f"{self.api_settings['url'].rstrip('/')}/api/documents/post_document/"
        token = self.api_settings["token"]
        auth_header = {"Authorization": f"Token {token}"}

        threading.Thread(
            target=self._run_upload,
            args=(snapshot, total, url, auth_header, progress),
            daemon=True,
            name="paperless-upload",
        ).start()

    def _run_upload(
        self,
        snapshot: list[dict[str, Any]],
        total: int,
        url: str,
        auth_header: dict[str, str],
        progress: ProgressDialog,
    ) -> None:
        """Worker für process_upload. UI-Updates ausschließlich über
        ``self.after(0, ...)``."""
        success_paths: list[str] = []
        failed_count = 0

        for idx, data in enumerate(snapshot, start=1):
            fname = sanitize_filename(data.get("suggested_name", ""))
            self.after(0, lambda i=idx, n=fname:
                       progress.update_progress(i - 1, f"Sende: {n}"))
            temp_export = os.path.join(TEMP_DIR, f"Export_{uuid.uuid4().hex[:6]}.pdf")
            try:
                self.export_final_pdf([data], temp_export)
                with open(temp_export, "rb") as f:
                    resp = requests.post(
                        url, headers=auth_header,
                        files={"document": (f"{fname}.pdf", f)},
                        timeout=60,
                    )
                if resp.status_code in (200, 201):
                    success_paths.append(data["path"])
                else:
                    failed_count += 1
                    logger.warning(
                        "Paperless-Upload abgelehnt: %s (Status %s, Body: %s)",
                        fname, resp.status_code, resp.text[:300],
                    )
            except Exception:
                failed_count += 1
                logger.exception("Upload fehlgeschlagen: %s", fname)
            finally:
                if os.path.exists(temp_export):
                    try:
                        os.remove(temp_export)
                    except OSError:
                        logger.debug("Export-Temp konnte nicht entfernt werden: %s", temp_export, exc_info=True)
            self.after(0, lambda i=idx: progress.update_progress(i))

        self.after(0, lambda: self._finalize_upload(progress, success_paths, failed_count, total))

    def _finalize_upload(
        self,
        progress: ProgressDialog,
        success_paths: list[str],
        failed_count: int,
        total: int,
    ) -> None:
        """Im UI-Thread: Progress schließen, Liste aufräumen, Ergebnis-Dialog."""
        progress.close()
        self._set_status_action("Bereit")

        if success_paths:
            self.file_data_list = [d for d in self.file_data_list if d["path"] not in success_paths]
            self.selected_paths = [p for p in self.selected_paths if p not in success_paths]
            if self.anchor_path in success_paths:
                self.anchor_path = None
            self.refresh_grid()

        if failed_count == 0 and success_paths:
            InfoDialog(self, "Erfolg", f"{len(success_paths)} Dokument(e) erfolgreich übertragen!")
        elif success_paths and failed_count > 0:
            InfoDialog(
                self, "Teilweise erfolgreich",
                f"{len(success_paths)} von {total} Dokument(en) übertragen.\n"
                f"{failed_count} fehlgeschlagen – fehlgeschlagene Dateien bleiben in der Liste.\n"
                "Details siehe gateway.log.",
                False,
                action_label="Log öffnen",
                action=self._open_log_file,
            )
        else:
            InfoDialog(
                self, "Senden fehlgeschlagen",
                "Kein Dokument wurde übertragen.\nBitte URL/Token in den Einstellungen prüfen.",
                is_error=True,
                action_label="Einstellungen öffnen",
                action=self.open_settings,
            )
