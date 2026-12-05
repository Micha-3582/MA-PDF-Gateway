# MA-PDF Gateway

Drag&Drop-Frontend für Paperless-ngx mit Bild-Optimierung, KI-Klassifizierung
und PDF-Vorverarbeitung. Akzeptiert PDFs, JPGs, PNGs und TXT-Dateien per
Drag&Drop, normalisiert sie auf A4, kann mehrere Dokumente zu einem Bündel
zusammenführen, Stempel/Unterschriften aufbringen — und schickt das Ergebnis
direkt an deine Paperless-ngx-Instanz oder speichert es lokal.

## Features

- **Drag&Drop-Import** von PDF, JPG/JPEG/PNG und TXT
- **A4-Normalisierung** aller eingehenden Dokumente
- **Smart-Export**: Text-Layer und PDF-Struktur bleiben erhalten, wo möglich — nur überauflösende eingebettete Bilder werden anhand ihrer tatsächlichen Darstellungsgröße auf 300 dpi heruntergerechnet, Transparenz bleibt erhalten (schützt vor `DecompressionBombError` und Speichermangel/SIGKILL in Paperless' OCR-Pipeline, z. B. bei Lohnabrechnungen mit riesig eingebettetem Logo)
- **Adaptiver Zoom-Cap** bei reinen Scan-PDFs (≤ 4 Mio. Pixel pro Seite)
- **Bildoptimierung** (Anti-Grauschleier) regelbar von 0–100 %
- **Seiten-Editor**: umordnen, rotieren, einzelne Seiten extrahieren, Optimierung pro Seite
- **Mini-Editor** zum Aufbringen von Text, Stempeln, Unterschriften und Logos
- **Bündeln** mehrerer Dokumente zu einem PDF
- **Kategorie für mehrere Dateien gleichzeitig**: alle markieren, bei einer Datei die Kategorie wählen – gilt für alle markierten
- **KI-Klassifizierung** lokal mit Ollama oder via Google Gemini: erkennt Kategorie, Datum, Aussteller, Betrag → schlägt sprechenden Dateinamen vor
- **Direkter Upload** an Paperless-ngx (Token-Auth), oder lokales Speichern
- **Logging** in `~/Documents/MA-PDF Gateway/gateway.log`
- **Crash-Handler**, **Single-Instance**, **Versions-Check**, **What's New**-Dialog

## Installation (Endnutzer)

Den Installer `MA-PDF-Gateway-v<version>.exe` aus den [Releases](https://github.com/Micha-3582/MA-PDF-Gateway/releases/latest) herunterladen und ausführen — keine Admin-Rechte nötig, kein UAC-Prompt. Die App wird unter `%LOCALAPPDATA%\Programs\MA-PDF Gateway` installiert.

### Updates

Die installierte App sucht beim Start nach einer neuen Version. Ist eine da, erscheint oben der Knopf **Update auf …**; „Jetzt aktualisieren“ lädt den Installer, prüft die SHA-256-Prüfsumme, installiert ohne Rückfragen und startet neu. Einstellungen bleiben erhalten. Manuell: Einstellungen → **Nach Updates suchen**.

Quelle sind die GitHub-Releases des in `pdf_gateway/version_check.py` eingetragenen Repos (`UPDATE_REPO`); sie müssen ohne Anmeldung lesbar sein. Ein Release braucht den Tag `v<version>` und den Anhang `MA-PDF-Gateway-v<version>.exe`.

Settings, Logs und Temp-Dateien liegen im Nutzerordner:

```
%USERPROFILE%\Documents\MA-PDF Gateway\
├── gateway_settings.json   # Paperless-URL, KI-Auswahl und Modelle, Optimierungs-Werte
├── gateway.log             # Diagnose-Log
└── Temp\                   # wird beim Beenden geleert
```

## Erste Schritte

1. App starten, Zahnrad-Icon links unten klicken → Einstellungen öffnen
2. Eintragen:
   - **Paperless URL** (z. B. `https://paperless.example.de`)
   - **Paperless Token** (im Paperless-Profil zu finden)
   - **KI-Analyse** (optional): **Lokal (Ollama)** oder **Gemini**, siehe unten
3. Speichern. Dateien per Drag&Drop ins Fenster ziehen. Buttons unten:
   - 🔗 **Bündeln** — markierte Dateien zu einem PDF zusammenführen
   - 🪄 **KI-Analyse** — Dateiname automatisch aus Doku-Inhalt vorschlagen
   - 💾 **Speichern** — lokal als PDF
   - 📤 **Senden** — direkt an Paperless

## KI-Analyse: lokal oder Gemini

In den Einstellungen unter **KI-Analyse** wählbar, voreingestellt ist **Lokal (Ollama)**.

**Lokal (Ollama)** — die Analyse läuft auf dem eigenen PC, kein Dokument verlässt den Rechner, kein API-Schlüssel nötig.

1. [Ollama](https://ollama.com/download) installieren und starten
2. Modell laden:

```powershell
ollama pull gemma4:12b
```

Das Modell ist rund 8 GB groß; sinnvoll ist eine Grafikkarte mit entsprechend viel Speicher. Der erste Beleg dauert etwas länger, weil das Modell geladen wird. Ein anderes Modell mit Bilderkennung kann in den Einstellungen eingetragen werden.

**Gemini** — das Deckblatt wird zur Analyse an Google gesendet. API-Key auf [aistudio.google.com](https://aistudio.google.com/app/apikey) erstellen und eintragen.

In beiden Fällen wird nur die erste Seite eines Dokuments ausgewertet. Die Vorschläge vor dem Senden kurz prüfen.

## Paperless-ngx Empfehlungen

Damit deine optimierten PDFs in Paperless ohne unnötige OCR-Last verarbeitet werden, in der Paperless-Config setzen:

```ini
PAPERLESS_OCR_MODE=skip                    # OCR übersprungen wenn Text-Layer vorhanden
PAPERLESS_OCR_SKIP_ARCHIVE_FILE=with_text  # kein doppeltes Archiv-PDF bei Text-Layer
PAPERLESS_OCR_THREADS=2                    # OCR-Last begrenzen
```

## Build aus dem Quellcode

### Voraussetzungen

- Python 3.10+
- Windows (für die GUI / tkinterdnd2)
- [PyInstaller](https://pyinstaller.org/) — `pip install pyinstaller`
- [Inno Setup 6](https://jrsoftware.org/isdl.php) (für den Installer)

### Build

```powershell
.\build.ps1 -Clean
```

Erzeugt:

- `dist\MA-PDF-Gateway\MA-PDF-Gateway.exe` — fertige App (one-folder)
- `installer\MA-PDF-Gateway-v<version>.exe` — Per-User-Installer

Flags:
- `-Clean` — `build/`, `dist/`, `installer/` vorher löschen
- `-SkipInstaller` — nur EXE bauen, keinen Inno-Setup-Lauf

### Direkt aus dem Quellcode starten (Entwicklung)

```powershell
python pdf-gateway.py
```

## Projektstruktur

```
PDF-Gateway/
├── pdf-gateway.py            # Entry-Point (schlank, nur DPI/tkdnd/Mainloop)
├── pdf_gateway/              # eigentliches Package
│   ├── __init__.py           # __version__
│   ├── constants.py          # A4-Maße, DPI, Pixel-Caps, Kategorien
│   ├── paths.py              # SETTINGS_DIR/TEMP_DIR/LOG_FILE/resource_path
│   ├── logging_setup.py      # File-Logger
│   ├── util.py               # sanitize_filename, fix_date_format, center_window
│   ├── settings.py           # Settings-Verwaltung (gateway_settings.json)
│   ├── security.py           # Token-/Key-Handling
│   ├── crash_handler.py      # Unhandled-Exception-Hook
│   ├── single_instance.py    # verhindert Mehrfachstart
│   ├── version_check.py      # Update: prüfen, laden, installieren
│   ├── whats_new.py          # "Was ist neu"-Dialog
│   ├── about.py              # About-Dialog
│   ├── ai.py                 # KI-Klassifizierung (Ollama/Gemini)
│   ├── image_ops.py          # enhance_document_image
│   ├── pdf_ops.py            # normalize_pdf_to_a4, calculate_safe_matrix, …
│   ├── widgets.py            # InfoDialog, LoadingSpinner, ToolTip, apply_icon
│   ├── editor_window.py      # MiniPDFEditor
│   ├── reorder_window.py     # VisualReorderWindow
│   ├── file_tile.py          # FileTile
│   └── app.py                # PaperlessNextGen (Hauptfenster + Workflow)
├── pdf-gateway.spec          # PyInstaller-Konfiguration
├── installer.iss             # Inno-Setup-Skript (Per-User-Installation)
├── build.ps1                 # Build-Automatisierung
├── icon.ico                  # App-Icon
├── LICENSE                   # AGPL-3.0
├── README.md                 # diese Datei
└── CHANGELOG.md              # Versionshistorie
```

## Versionierung

Folgt [Semantic Versioning](https://semver.org/lang/de/):
- **PATCH** (1.2.x) — Bugfixes, keine sichtbaren Änderungen
- **MINOR** (1.x.0) — neue Features, abwärtskompatibel
- **MAJOR** (x.0.0) — Breaking Changes (z. B. Settings-Format)

Die aktuelle Version steht in `pdf_gateway/__init__.py` (`__version__`).
Sie wird vom Build-Skript automatisch übernommen — also nur dort ändern.

## Lizenz

© MA-Multiservice.de

Freie Software unter der [GNU Affero General Public License v3.0](LICENSE): Nutzen, Ändern und Weitergeben ist erlaubt; wer das Programm oder eine geänderte Fassung weitergibt, muss den Quellcode unter derselben Lizenz mitliefern. Ohne jede Gewährleistung.

Wichtige Bestandteile: [PyMuPDF](https://github.com/pymupdf/PyMuPDF) (AGPL-3.0), [img2pdf](https://gitlab.mister-muffin.de/josch/img2pdf) (LGPL-3.0).
