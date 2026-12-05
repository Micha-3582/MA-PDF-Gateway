"""'Was ist neu'-Dialog.

Zeigt die Highlights der aktuellen Version beim ersten Start nach einem
Update – komplett offline, ohne Server-Aufruf. Die Highlights pflegen
wir hier im Quellcode (sind also Teil des Builds und immer konsistent
mit der Version, die der Nutzer gerade gestartet hat).

Aufruf:
    if should_show_release_notes(settings):
        show_release_notes(parent, settings)
"""
from __future__ import annotations

import os
import subprocess
import sys
import tkinter as tk
from typing import Any

from . import __version__
from .logging_setup import logger
from .paths import resource_path
from .util import center_window
from .widgets import apply_icon


# Highlights pro Version. Strings werden im Dialog aufgelistet (mit Bullets).
# Wenn eine Version hier fehlt, zeigt der Dialog "Vollständige Details im
# Changelog" – siehe show_release_notes().
RELEASE_NOTES: dict[str, list[str]] = {
    "1.9.0": [
        "Update-Knopf: Das Programm meldet eine neue Version und installiert sie auf Wunsch selbst. Suche auch in den Einstellungen unter „Nach Updates suchen“.",
        "KI-Analyse jetzt auch lokal mit Ollama (voreingestellt); für Gemini in den Einstellungen umschalten.",
    ],
    "1.8.0": [
        "KI-Analyse jetzt auch lokal mit Ollama: In den Einstellungen unter „KI-Analyse“ zwischen „Lokal (Ollama)“ und „Gemini“ wählen. Lokal verlässt kein Dokument den PC und es ist kein API-Schlüssel nötig. Lokal ist jetzt voreingestellt; für Gemini einfach umschalten.",
        "Fix: Beträge mit Tausenderpunkt (z. B. 1.286,45) werden richtig erkannt – vorher bekam die Datei keinen Namensvorschlag.",
    ],
    "1.6.2": [
        "Neue Kategorien: 'Kochrezepte' und 'Zertifikate' stehen jetzt in der Kategorie-Auswahl zur Verfuegung.",
    ],
    "1.6.1": [
        "Fix: Zahnrad-Button im Footer wurde bei hoher DPI-Skalierung abgeschnitten. Footer-Layout von place() auf pack() umgestellt – passt sich jetzt automatisch an jede Skalierungsstufe an.",
    ],
    "1.6.0": [
        "DPI-Kompatibilität: Alle Dialoge (Bestätigung, Hinweis, Fortschritt, Über, Crash) haben keine feste Pixel-Größe mehr – sie passen sich automatisch an die Windows-DPI-Skalierung (125 %, 150 % …) an. Auf Hochdpi-Monitoren oder Firmen-Laptops mit Skalierung waren Buttons bisher außerhalb des sichtbaren Bereichs.",
        "Alle Dialoge öffnen jetzt zentriert auf dem Monitor statt relativ zum Elternfenster – verhindert, dass Fenster halb hinter der Taskleiste verschwinden.",
    ],
    "1.5.9": [
        "Fenster-Position und -Größe werden jetzt beim Schließen automatisch gespeichert und beim nächsten Start wiederhergestellt – inkl. maximiertem Zustand.",
        "Neuer Button „Zurücksetzen“ in den Einstellungen: holt das Hauptfenster zurück auf den Default 1000×670 in der Bildschirmmitte.",
        "Spaltenbreite im Datei-Raster ehrlicher kalibriert (200 px statt 210 px) – auf FHD-Bildschirmen passt jetzt eine Spalte mehr.",
    ],
    "1.5.8": [
        "Fix: Beim maximierten Fenster wurde die letzte Tile-Spalte rechts angeschnitten. Spaltenbreite ist jetzt konservativer berechnet (210 px statt 180 px) – lieber eine Spalte weniger als ein abgeschnittenes Tile.",
        "Online-Update-Check und das zugehörige Settings-Feld wurden entfernt.",
    ],
    "1.5.7": [
        "Datei-Raster nutzt jetzt die volle Fensterbreite. Beim Maximieren oder Vergrößern werden automatisch mehr Spalten verwendet (bei 1920 px Bildschirmbreite z. B. 10 Spalten statt der bisherigen 4).",
    ],
    "1.5.6": [
        "Fix: Nach Löschen einer Datei und erneutem Drag-Over erschien ein „weißes Loch“ in der blauen Drop-Fläche an der Position der gelöschten Kachel. Drop-Bereich wird jetzt auf allen drei Layern (Canvas, Frame, Hint) einheitlich umgefärbt.",
    ],
    "1.5.5": [
        "Fix: Blauer Drag&Drop-Hintergrund blieb nach dem Ablegen einer Datei hängen – Canvas wird jetzt direkt nach dem Drop zurückgesetzt (tkinterdnd2 feuert <<DropLeave>> beim echten Drop nicht).",
        "Fix: Lupe im Seiten-Editor öffnet jetzt in der Bildschirmmitte statt halb hinter der Taskleiste.",
        "Fix: Seiten-Editor-Fenster (620×850) öffnet ebenfalls zentriert auf dem Monitor und wird bei Bedarf an die Arbeitsfläche angeclampt.",
    ],
    "1.5.4": [
        "Kritischer Fix: Drag&Drop einer PDF brach mit NameError ab (Regression aus dem FileTile-Refactor in v1.5.1). Import funktioniert wieder.",
    ],
    "1.5.3": [
        "Anzeige-Bug im „Was ist neu“-Dialog endgültig behoben: lange Sätze wurden am Zeilenende um ein bis drei Zeichen abgeschnitten (Tk-Wraplength-Falle). Wraplength ist jetzt dynamisch an die Fensterbreite gekoppelt.",
    ],
    "1.5.2": [
        "Tippfehler im „Was ist neu“-Dialog (v1.5.1) korrigiert.",
        "Dialog-Layout entzerrt: längere Sätze werden jetzt zuverlässig komplett angezeigt.",
    ],
    "1.5.1": [
        "Fix: „Was ist neu“-Dialog wurde bei jedem Start erneut gezeigt – Markierung „gesehen“ wird jetzt zuverlässig persistiert.",
        "Upload an Paperless läuft jetzt im Hintergrund-Thread – das Hauptfenster bleibt auch bei vielen Dokumenten reaktionsfähig.",
        "Datei-Raster cached die Kacheln: Selektionsklicks und KI-Batch sind spürbar schneller bei vielen Dateien.",
        "Kleinere Härtungen: stabilere Dateiendungs-Erkennung beim Import, sauberere keyring-Probe.",
    ],
    "1.5.0": [
        "Update-Check (optional): App prüft beim Start gegen eine konfigurierbare URL, ob eine neue Version verfügbar ist – kein Auto-Download, nur ein dezenter Banner.",
        "„Was ist neu“-Dialog beim ersten Start nach einem Update.",
        "Changelog wird mit der App ausgeliefert (über den About-Dialog erreichbar).",
    ],
    "1.4.0": [
        "Tastatur-Shortcuts: Strg+S (Speichern), Strg+Enter (Senden), Strg+B (Bündeln), Strg+, (Einstellungen), F1 (Über), Strg+A (Alle), Entf (Auswahl), Esc (Dialog schließen).",
        "Status-Bar mit Dateianzahl, aktueller Aktion und Paperless-Verbindungsstatus.",
        "About-Dialog (F1) mit Buttons für Webseite, Daten-Ordner und Log.",
        "Drag&Drop-Hover-Highlight und echte Progress-Bars für KI-Batch und Upload.",
        "Bestätigungs-Dialog vor dem Senden; bessere Fehlermeldungen mit Action-Button (z. B. „Einstellungen öffnen“).",
    ],
    "1.3.0": [
        "Paperless-Token und Gemini-API-Key liegen jetzt im Windows Credential Manager (DPAPI-verschlüsselt) statt im Klartext.",
        "Globaler Crash-Handler: unbehandelte Fehler zeigen einen Dialog mit „Log öffnen“-Button statt eines stillen Absturzes.",
        "Single-Instance-Lock: ein zweiter Start fokussiert das vorhandene Fenster.",
        "Settings-Datei mit Schema-Versionierung und automatischer Reparatur bei JSON-Schaden.",
    ],
    "1.2.0": [
        "Code in Module aufgeteilt – Wartbarkeit und Stabilität deutlich verbessert.",
        "Versionsanzeige im Fenstertitel und Header.",
    ],
    "1.1.0": [
        "Smart-Export für Hybrid-PDFs: Text-Layer bleibt erhalten, nur übergroße eingebettete Bilder werden heruntersampled.",
        "Adaptiver DPI-Cap schützt Paperless vor DecompressionBomb-Fehlern.",
        "File-Logger (~/Documents/MA-PDF Gateway/gateway.log).",
        "Upload mit Partial-Success: fehlgeschlagene Dateien bleiben in der Liste.",
    ],
}


def should_show(settings: dict[str, Any]) -> bool:
    """True, wenn die aktuell laufende Version noch nicht „gesehen“ wurde."""
    last_seen = str(settings.get("last_seen_version", "")).strip()
    return last_seen != __version__


def mark_seen(settings: dict[str, Any]) -> None:
    """Markiert die aktuelle Version als gesehen UND persistiert die
    Settings direkt. Wird aus dem ``_close``-Callback des Dialogs gerufen
    – ohne diesen Save würde der Dialog beim nächsten Start erneut
    erscheinen (``show_release_notes`` ist nicht blockierend, der Caller
    weiß also nicht, wann der Nutzer den Dialog schließt).
    """
    settings["last_seen_version"] = __version__
    # Lokaler Import: verhindert Zirkularimport (settings -> whats_new sollte
    # nie passieren, aber wir gehen auf Nummer sicher).
    try:
        from . import settings as _settings_module
        _settings_module.save(settings)
    except Exception:
        logger.exception("Settings-Save nach 'Was-ist-neu'-Dialog fehlgeschlagen")


def show_release_notes(parent: tk.Misc, settings: dict[str, Any]) -> None:
    """Zeigt den Was-ist-neu-Dialog für die aktuelle Version."""
    notes = RELEASE_NOTES.get(__version__)

    win = tk.Toplevel(parent)
    win.title(f"Was ist neu in v{__version__}")
    win.geometry("580x480")
    win.resizable(False, False)
    win.configure(bg="white")
    win.transient(parent)
    win.grab_set()
    apply_icon(win)

    main_f = tk.Frame(win, bg="white", padx=25, pady=20)
    main_f.pack(expand=True, fill="both")

    tk.Label(
        main_f, text=f"🎉 Willkommen in Version {__version__}",
        font=("Segoe UI", 14, "bold"), bg="white", fg="#0078d7",
    ).pack(anchor="w", pady=(0, 4))

    tk.Label(
        main_f, text="Das ist neu seit deinem letzten Start:",
        font=("Segoe UI", 10), bg="white", fg="#666",
    ).pack(anchor="w", pady=(0, 12))

    # Scroll-Bereich für die Liste
    list_frame = tk.Frame(main_f, bg="white", bd=1, relief="solid")
    list_frame.pack(fill="both", expand=True)

    canvas = tk.Canvas(list_frame, bg="#fafbfc", highlightthickness=0)
    sb = tk.Scrollbar(list_frame, orient="vertical", command=canvas.yview)
    inner = tk.Frame(canvas, bg="#fafbfc")
    canvas.create_window((0, 0), window=inner, anchor="nw", tags="inner")
    canvas.configure(yscrollcommand=sb.set)
    canvas.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))

    # WICHTIG: Wraplength muss dynamisch an die tatsächliche Canvas-Breite
    # gekoppelt werden. Wenn `wraplength` (Pixel) GRÖSSER ist als das fertig
    # gelayoutete Label-Widget, clippt Tk den Text am Widget-Rand statt einen
    # zweiten Wrap zu setzen – die letzten Zeichen einer Zeile verschwinden
    # dann scheinbar grundlos. Das war die Ursache für die "frier"/"angezei"-
    # Anzeigefehler bis einschließlich v1.5.2.
    text_labels: list[tk.Label] = []

    def _on_canvas_resize(e: tk.Event) -> None:
        canvas.itemconfig("inner", width=e.width)
        # row-padx (12 + 12) + Bullet-Label + Spacer (~28) + Sicherheits-
        # puffer für DPI-Rundung -> 60 px Abzug.
        wrap = max(120, e.width - 60)
        for lbl in text_labels:
            lbl.config(wraplength=wrap)

    canvas.bind("<Configure>", _on_canvas_resize)

    if notes:
        for item in notes:
            row = tk.Frame(inner, bg="#fafbfc", padx=12, pady=6)
            row.pack(fill="x")
            tk.Label(
                row, text="•", font=("Segoe UI", 11, "bold"),
                bg="#fafbfc", fg="#0078d7", anchor="nw",
            ).pack(side="left", padx=(0, 8))
            text_lbl = tk.Label(
                row, text=item, font=("Segoe UI", 10),
                bg="#fafbfc", fg="#222", anchor="w", justify="left",
            )
            text_lbl.pack(side="left", fill="x", expand=True)
            text_labels.append(text_lbl)
    else:
        fallback_lbl = tk.Label(
            inner,
            text="Details findest du im vollständigen Changelog.",
            font=("Segoe UI", 10, "italic"), bg="#fafbfc", fg="#666",
            padx=12, pady=20, anchor="w", justify="left",
        )
        fallback_lbl.pack(anchor="w", fill="x")
        text_labels.append(fallback_lbl)

    # Button-Reihe
    btn_row = tk.Frame(main_f, bg="white")
    btn_row.pack(side="bottom", pady=(15, 0))

    def _open_full_changelog() -> None:
        target = _find_changelog_path()
        if not target or not os.path.exists(target):
            logger.warning("CHANGELOG.md nicht gefunden: %s", target)
            return
        try:
            if sys.platform.startswith("win"):
                os.startfile(target)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", target])
            else:
                subprocess.Popen(["xdg-open", target])
        except Exception:
            logger.exception("CHANGELOG.md konnte nicht geöffnet werden")

    def _close() -> None:
        mark_seen(settings)
        win.destroy()

    tk.Button(
        btn_row, text="📜 Vollständiges Changelog", command=_open_full_changelog,
        bg="#6c757d", fg="white", font=("Segoe UI", 9, "bold"),
        bd=0, relief="flat", cursor="hand2",
        activebackground="#5a6268", activeforeground="white", padx=10, pady=5,
    ).pack(side="left", padx=5)

    tk.Button(
        btn_row, text="Verstanden", command=_close,
        bg="#28a745", fg="white", font=("Segoe UI", 10, "bold"),
        bd=0, relief="flat", cursor="hand2",
        activebackground="#218838", activeforeground="white", padx=20, pady=5,
    ).pack(side="left", padx=5)

    win.bind("<Escape>", lambda _e: _close())
    win.bind("<Return>", lambda _e: _close())
    win.protocol("WM_DELETE_WINDOW", _close)
    center_window(win, parent)


def _find_changelog_path() -> str | None:
    """Sucht die CHANGELOG.md – im Source-Lauf neben dem Package, im
    PyInstaller-Build wird sie über ``resource_path`` ausgeliefert."""
    candidates = [
        resource_path("CHANGELOG.md"),
        os.path.join(os.path.dirname(os.path.dirname(__file__)), "CHANGELOG.md"),
    ]
    for c in candidates:
        if c and os.path.exists(c):
            return c
    return None
