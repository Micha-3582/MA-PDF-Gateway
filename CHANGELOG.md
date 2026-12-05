# Changelog

Alle nennenswerten Änderungen werden hier dokumentiert.
Format orientiert sich an [Keep a Changelog](https://keepachangelog.com/de/1.1.0/).

## [1.9.0] — 2026-12-05

### Hinzugefügt
- **Update aus dem Programm heraus:** Beim Start wird nach einer neuen Version gesucht; ist eine da, erscheint oben ein Knopf. „Jetzt aktualisieren“ lädt den Installer, vergleicht die SHA-256-Prüfsumme, installiert ohne Rückfragen und startet neu. Einstellungen bleiben erhalten. Außerdem „Nach Updates suchen“ in den Einstellungen.

### Geändert
- Das Programm ist jetzt **Open Source unter AGPL-3.0**; Quellcode und Installer liegen öffentlich auf GitHub.

---

## [1.8.0] — 2026-12-05

### Hinzugefügt
- **Lokale KI-Analyse mit Ollama** als Alternative zu Gemini, umschaltbar in den Einstellungen („KI-Analyse: Lokal (Ollama) / Gemini“). Lokal ist kein API-Schlüssel nötig und kein Dokument verlässt den PC (Anfragen gehen nur an `127.0.0.1:11434`). Modell vorbelegt mit `gemma4:12b`. **Lokal ist die neue Voreinstellung**, auch für bestehende Installationen; wer weiter Gemini nutzen will, stellt in den Einstellungen um (der gespeicherte API-Schlüssel bleibt erhalten).
- Klare Meldung, wenn Ollama nicht läuft oder das Modell nicht installiert ist; schlägt die lokale Analyse bei einzelnen Dateien fehl, erscheint eine Sammelmeldung.

### Behoben
- **Beträge mit Tausenderpunkt** (`1.286,45`) führten zu einem Fehler, die Datei bekam keinen Namensvorschlag.
- Fehlende Angaben, die das Modell als Text `null` liefert, landen nicht mehr im Dateinamen; ohne Datum entsteht kein doppelter Unterstrich mehr.
- Eine Kategorie außerhalb der Auswahlliste wird auf „Information“ gesetzt.

### Geändert
- Die KI-Logik liegt jetzt UI-frei in `pdf_gateway/ai.py`.
- Das Einstellungsfenster passt seine Höhe an die sichtbaren Felder an.

---

## [1.7.0] — 2026-11-09

### Hinzugefügt
- **Kategorie für alle markierten Dateien:** Wählt man bei einer markierten Datei von Hand eine Kategorie, bekommen jetzt alle markierten Dokumente diese Kategorie (inkl. Präfix im Dateinamen). Ist die Datei, an der gewählt wird, nicht markiert, gilt die Wahl wie bisher nur für diese eine Datei.

---

## [1.6.4] — 2026-11-04

### Behoben
- **Lohnabrechnungen (Entgeltnachweis aus dem Lohnbüro) ließen sich nicht in Paperless importieren** – der Worker brach mit `Worker exited prematurely: signal 9 (SIGKILL)` ab. Ursache: Das Firmenlogo (nur ~3 × 1 cm groß) war mit 11396 × 3983 Pixeln (≈ 8900 dpi, 45 MP) samt Transparenzmaske eingebettet. Die Datei ist nur ~900 KB groß, entpackt aber braucht jede Seite weit über 100 MB RAM, sodass der Kernel den Paperless-Worker wegen Speichermangel beendet.
- **Smart-Export rechnet Bilder jetzt nach effektiver Auflösung herunter** (Pixel ÷ tatsächliche Darstellungsgröße auf der Seite) statt nur nach einer festen Pixel-Obergrenze: Bilder über 400 dpi werden auf 300 dpi verkleinert, die Obergrenze von 10 MP pro Bild gilt zusätzlich. Das Logo oben schrumpft damit von 45,4 MP auf 0,05 MP (383 × 134 px); Text-Layer und Seitenstruktur bleiben erhalten.
- **Transparenzmasken (SMask) gehen beim Verkleinern nicht mehr verloren** und werden mitskaliert. Außerdem bleibt keine unbenutzte zweite Bildkopie mehr in der Datei zurück.
- Bilder mit Stencil-/Color-Key-Maske, die sich nicht sicher verkleinern lassen, lösen den Raster-Export als Fallback aus, statt ein kaputtes PDF zu erzeugen.

### Geändert
- Die Bild-Verkleinerung steckt jetzt als eigenständige, UI-freie Funktion `shrink_oversized_images()` in `pdf_ops.py` (vorher inline in `app.py`).

---

## [1.6.3] — 2026-08-21

### Behoben
- **KI-Analyse crashte bei gebündelten PDFs mit `AttributeError: 'list' object has no attribute 'get'`.** Bei mehrseitigen Bündeln hat Gemini das Deckblatt gelegentlich als mehrere Belege interpretiert und statt eines einzelnen JSON-Objekts ein JSON-Array zurückgegeben. Prompt stellt jetzt klar, dass nur das Deckblatt/der erste Beleg zählt und immer genau ein Objekt erwartet wird; zusätzlich fängt der Code ein Array defensiv ab (nimmt das erste Element).

---

## [1.6.2] — 2026-05-27

### Hinzugefügt
- **Neue Kategorien:** „Kochrezepte" und „Zertifikate" in der Kategorie-Auswahl ergänzt.

---

## [1.6.1] — 2026-05-27

### Behoben
- **Zahnrad-Button im Footer bei hoher DPI-Skalierung abgeschnitten.** Der Button wurde mit `place(relx=0.02)` positioniert, gemischt mit `pack()` für den Rest des Footers. Bei 125 %/150 % DPI-Skalierung passte die automatisch berechnete Footer-Höhe nicht zum `place`-positionierten Button – er ragte aus dem Frame heraus. Fix: Footer-Layout komplett auf `pack()` umgestellt (`side="left"` für Zahnrad, `expand=True` für Buttons in der Mitte, `side="right"` für Copyright).

---

## [1.6.0] — 2026-05-27

### Behoben
- **DPI-Skalierung: Buttons in Dialogen außerhalb des sichtbaren Bereichs.** Auf Windows-Rechnern mit 125 % oder 150 % DPI-Skalierung (typisch bei Firmenlaptops mit hochauflösenden Bildschirmen) überstiegen die Dialoge ihre hartkodierten Pixel-Maße – der untere Bereich mit den Buttons war abgeschnitten und konnte weder geklickt noch per Resize erreicht werden (wegen `resizable(False, False)`).
  - Betroffen: `ConfirmDialog`, `InfoDialog`, `ProgressDialog`, `About-Dialog`, `Crash-Handler-Dialog`.
  - Fix: Feste `geometry()`-Angabe entfernt, `resizable(True, True)` gesetzt, `minsize()` als Untergrenze, `wraplength` dynamisch an Fensterbreite gekoppelt.
- **Alle Dialoge zentrieren auf dem Monitor** statt relativ zum Elternfenster. Verhindert, dass Fenster halb hinter der Taskleiste verschwinden, wenn das Elternfenster selbst am unteren Bildschirmrand positioniert ist.
- **Grammatikfehler im Bestätigungs-Dialog**: „1 Dokument werden" → „1 Dokument **wird**" (Singular/Plural-Unterscheidung korrigiert).

---

## [1.5.9] — 2026-05-27

### Hinzugefügt
- **Fenster-Position und -Größe werden persistiert.** Beim Schließen wird via `_persist_window_geometry()` die aktuelle `geometry()` (bzw. das `state == 'zoomed'`-Flag) in den Settings gespeichert. Beim nächsten Start ruft `_restore_window_geometry()` die Position wieder ab. Neue Settings-Defaults: `window_geometry: ""`, `window_maximized: False`.
- **Reset-Button in den Einstellungen.** Setzt die gespeicherte Position auf leer, holt das laufende Fenster sofort zurück auf 1000×670 in der Bildschirmmitte und persistiert.

### Geändert
- **Slot-Breite im Datei-Raster auf 200 px (statt 210 px) korrigiert.** Die echte Tile-Reqwidth liegt bei 170 px – plus 2×15 px Grid-Padding = exakt 200 px. Die zusätzlichen 10 px „DPI-Reserve“ in v1.5.8 waren zu großzügig und kosteten auf FHD-Bildschirmen eine Spalte. Bei 1860 px Canvas: 9 Spalten statt 8.

---

## [1.5.8] — 2026-05-27

### Behoben
- **Letzte Tile-Spalte rechts angeschnitten.** Die Slot-Breite war auf `TILE_W + 30 = 180 px` veranschlagt, die echte Tile-Größe ist aber 170 px + 2×15 grid-padx = 200 px. Bei knappen Canvas-Breiten passten rein rechnerisch eine Spalte mehr als physisch hineinpassten – die letzte Tile clippte am rechten Rand. Slot-Breite jetzt auf `TILE_W + 60 = 210 px` (200 px echte Größe + 10 px DPI-/Rundungs-Reserve). Bei 950 px Canvas: 4 Spalten statt 5, alle voll im Blick.

### Entfernt
- **Online-Update-Check** und der zugehörige Settings-Eintrag „Update-Check-URL". Komplette Versions-Banner-Logik (`_show_update_banner`, `update_banner`-Attribut, `version_check`-Import in `app.py`) raus. Die Settings-Schema-Migration für ältere JSONs bleibt unverändert kompatibel – das Feld `update_check_url` wird ggf. einfach ignoriert. `version_check.py` selbst bleibt im Repo als Dead-Code für späteren Wiedereinbau.
- Settings-Fenster ist von 540 px auf 440 px Höhe geschrumpft (kein Update-URL-Feld mehr).

---

## [1.5.7] — 2026-05-27

### Geändert
- **Datei-Raster passt sich an die Fensterbreite an.** Die Spaltenzahl war bisher hardcoded auf 4 (`i // 4, i % 4`). Bei maximiertem Fenster (1920 px) blieb rechts ein großer ungenutzter Bereich.
  - Fix: Neuer `_compute_columns()`-Helper berechnet aus der Canvas-Breite und `TILE_W + 30 px` Slot-Breite die passende Spaltenzahl. Ein `<Configure>`-Bind auf der Canvas triggert ein Re-Layout der bereits gerenderten Tiles (über `grid_configure` auf den gecachten Tiles – keine PDF-Re-Renderings).
  - Resultat: 950 px Canvas → 5 Spalten, 1500 px → 8, 1900 px → 10. Scrollregion wird nach jedem Re-Layout neu berechnet.

---

## [1.5.6] — 2026-05-27

### Behoben
- **„Weißes Loch“ in der blauen Drop-Fläche nach Löschen einer Datei.** Wenn der Nutzer eine Datei droppte, sie wieder löschte und dann erneut etwas reinzog, erschien an der Position der gelöschten Kachel ein helles Rechteck auf der ansonsten blauen Drop-Fläche.
  - Ursache: Die Drop-Area besteht aus drei übereinander gelagerten Layern – `tk.Canvas`, ein über `create_window` eingebettetes `scroll_frame` mit dem FileTile-Grid und das `drop_hint`-Label. Beim Drag-Over wurden bisher nur Canvas und Hint umgefärbt; das `scroll_frame` blieb grau. Solange das Frame leer ist, wäre es 0×0 px – aber Tk schrumpft Grid-Container nach `destroy()` der Kinder nicht zuverlässig auf 0 zurück, sodass der ehemalige Slot der gelöschten Tile als hellgraues Rechteck durchschimmerte.
  - Fix: Alle drei Layer werden jetzt im neuen `_apply_drop_bg()`-Helper synchron umgefärbt. Zusätzlich erzwingt `refresh_grid()` nach dem `destroy()` der Kinder ein `update_idletasks()` + Reset der `scrollregion`, damit Layout-Reste nicht nachhallen.

---

## [1.5.5] — 2026-05-27

### Behoben
- **Blauer Drag&Drop-Hintergrund blieb nach dem Drop hängen.** `tkinterdnd2` feuert `<<DropLeave>>` nicht, wenn die Datei tatsächlich abgelegt wurde – nur beim Rausziehen. Ohne expliziten Reset am Ende von `handle_drop` blieb der blaue Canvas-Hintergrund bestehen, und nach dem Löschen der Datei (Kachel weg → Drop-Hint sichtbar) sah der Nutzer ein „weißes Loch im blauen Hintergrund". Fix: `_reset_drop_visual()` wird jetzt am Ende von `handle_drop` gerufen.
- **Lupe im Seiten-Editor öffnete halb außerhalb des Monitors.** `preview_win` wurde über `center_window(preview_win, self)` relativ zum `VisualReorderWindow` zentriert. Weil das Elternfenster selbst nah am unteren Rand war, rutschte die Lupe teils hinter die Taskleiste. Fix: `center_window_on_screen(preview_win)` mit Taskleisten-Reserve (60 px) und Höhen-Clamping.
- **Seiten-Editor-Fenster (620×850) öffnete ebenfalls relativ zum Hauptfenster.** Bei kleinen Monitoren oder ungünstiger Hauptfenster-Position konnte der untere Rand hinter die Taskleiste rutschen. Fix: `center_window_on_screen(self)` statt `center_window(self, parent)`.

---

## [1.5.4] — 2026-05-27

### Behoben
- **Kritisch: Drag&Drop einer PDF crashte mit `NameError: name 'p_count' is not defined`.** Regression aus dem `FileTile`-Refactor in v1.5.1: beim Umbenennen der lokalen `p_count`-Variable auf `self._p_count` wurde eine Stelle (`if p_count >= 1:` für den Editor-Button) übersehen. Das schlug erst zur Laufzeit beim ersten Datei-Import zu – kein Static-Check und kein reiner Import-Smoketest hat das erwischt. Fix + Runtime-Test des kompletten `FileTile`-Pfads (Init, `set_selected`, `sync_from_data`) eingebaut.

---

## [1.5.3] — 2026-05-27

### Behoben
- **Anzeige-Bug im „Was ist neu“-Dialog endgültig behoben.** Vorher wurden längere Sätze nicht etwa umgebrochen, sondern am Zeilenende **abgeschnitten** – ein bis mehrere Zeichen verschwanden grundlos (im Build: „frier“ statt „friert“, „angezei“ statt „angezeigt.“).
  - Ursache: Tk's `tk.Label` clippt seinen Text am Widget-Rand, wenn `wraplength` (Pixel) **größer** ist als das tatsächlich gelayoutete Widget. Ein fester `wraplength`-Wert ist deshalb gefährlich, sobald das Label in einem `expand=True`-Container sitzt, dessen Breite sich aus Scrollbar, Paddings und DPI-Scaling ergibt – die effektive Breite ist immer kleiner als die nominelle Container-Breite.
  - Fix: `wraplength` wird jetzt dynamisch an die Canvas-Breite gekoppelt (`canvas.<Configure>`-Handler) – damit ist es konstruktiv immer kleiner als das Widget.

---

## [1.5.2] — 2026-05-27

### Behoben
- **„Was ist neu“-Dialog (v1.5.1) zeigte einen Tippfehler** an („frier" statt „friert"). Ursache war eine ungünstige Wort-Trennung im Tk-Word-Wrap bei `wraplength=420` – das „t“ rutschte unsichtbar auf die nächste Zeile. Der Satz wurde umformuliert (Wort raus) und das Dialog-Fenster etwas verbreitert (`520 → 580`, `wraplength 420 → 480`), damit lange Sätze nicht mehr an der Wrap-Grenze hängen.

---

## [1.5.1] — 2026-05-27

### Behoben
- **„Was ist neu“-Dialog kam bei jedem Start erneut**: Der Dialog ist nicht blockierend, das Speichern der `last_seen_version` lief deshalb, *bevor* der Nutzer den Dialog schloss. Die Markierung wandert jetzt in `whats_new.mark_seen()` und wird vom Schließen-Callback selbst persistiert.
- **`fix_date_format`**: irreführendes `for … return` durch `re.search` + `if match` ersetzt.
- **`keyring`-Probe**: der Test-Eintrag `__probe__` wird in beiden Pfaden (Erfolg/Fehler) zuverlässig wieder gelöscht – kein verwaister Eintrag mehr im Credential Manager.
- **Dateiendungs-Erkennung beim Drop**: nutzt jetzt `os.path.splitext`, statt mit `split('.')[-1]` bei Namen wie `datei.PDF.bak` daneben zu greifen.

### Geändert
- **Upload an Paperless läuft jetzt in einem Worker-Thread** (analog zur KI-Analyse). Das Hauptfenster friert beim Senden vieler/großer Dokumente nicht mehr ein. Die Reihenfolge wird aus `file_data_list` statt aus dem Widget-Tree gelesen – stabiler gegen UI-Refactorings.
- **`refresh_grid` mit Tile-Cache**: ist die Liste der Pfade unverändert (z. B. Selektionsklick, KI-Update einer einzelnen Datei), werden die existierenden Kacheln wiederverwendet – nur Border-Farbe und Entry/Combobox werden synchronisiert. Vorher rendert jeder Klick alle PDFs neu (Pixmap je Tile). Spürbar schneller ab ~20 Dateien.
- `FileTile` cached die Seitenanzahl, statt das PDF zweimal zu öffnen.

---

## [1.5.0] — 2026-05-26

### Hinzugefügt
- **Update-Check** (optional, in den Einstellungen aktivierbar): Beim Start prüft die App im Hintergrund gegen eine konfigurierbare JSON-URL, ob eine neue Version verfügbar ist. Bei einem Treffer erscheint ein dezenter gelber Banner unter dem Header mit "Mehr erfahren"-Button, der den Download-Link öffnet. Der Banner ist jederzeit per ✕ ausblendbar. Default-URL ist leer – kein Check ohne explizite Konfiguration.
  - Format des Endpoints: `{"version": "1.6.0", "download_url": "https://...", "notes": "..."}` (`notes` darf auch eine Liste sein).
- **"Was ist neu"-Dialog** beim ersten Start nach einem Update mit den Highlights der jetzt laufenden Version und Button zum vollständigen Changelog. Vollständig offline, kein Server-Aufruf.
- **CHANGELOG.md wird mit der App ausgeliefert** – im PyInstaller-Bundle erreichbar über den "Vollständiges Changelog"-Button.

### Geändert
- Einstellungs-Dialog leicht vergrößert, um das neue Update-URL-Feld unterzubringen.

---

## [1.4.0] — 2026-05-26

### UX-Polish
- **Tastatur-Shortcuts** im Hauptfenster: `Strg+S` Speichern · `Strg+Enter` Senden · `Strg+B` Bündeln · `Strg+,` Einstellungen · `F1` Über-Dialog · `Strg+A` alle auswählen · `Entf` Auswahl entfernen.
- **`Esc` schließt alle Dialoge** und Toplevel-Fenster (Editor, Seiten-Editor, Settings, Hinweis-Dialoge, About).
- **Status-Bar** zwischen Drop-Area und Footer: zeigt Datei-Anzahl + Auswahl, aktuelle Aktion und Paperless-Verbindungsstatus (🟢/🔴).
- **About-Dialog** (F1): Version, Build-Datum, Copyright, Buttons "Webseite", "Daten-Ordner", "Log öffnen".
- **Drag&Drop visueller Hover**: die Drop-Area färbt sich beim Ziehen einer Datei blau.
- **Tooltips überall**: Aktive Buttons zeigen jetzt Hilfetexte mit Shortcut-Hinweis. Deaktivierte Buttons zeigen weiterhin den Grund (z. B. "API-Key fehlt").
- **Bestätigungs-Dialog vor "Senden"** mit Zusammenfassung: *"X Dokumente werden an `<host>` übertragen. Fortfahren?"*
- **Echte Fortschritts-Balken** mit Prozent und aktuellem Datei-Hinweis für KI-Batch und Upload-Sequenzen — kein blinder Spinner mehr.

### Fehlermeldungen
- Hinweis-Dialoge können jetzt einen **zweiten Action-Button** anbieten. Wird genutzt für:
  - "Paperless nicht konfiguriert" → *"Einstellungen öffnen"*
  - "Gemini API-Key ungültig" → *"Einstellungen öffnen"*
  - "Senden teilweise fehlgeschlagen" → *"Log öffnen"*
  - "Speichern fehlgeschlagen" → *"Log öffnen"*

---

## [1.3.0] — 2026-05-26

### Sicherheit
- **Paperless-Token und Gemini-API-Key** werden ab sofort im **Windows Credential Manager** (via `keyring`) abgelegt, statt im Klartext in der Settings-Datei. Die Werte sind DPAPI-verschlüsselt und nur unter dem aktuellen Windows-Account entschlüsselbar.
- **Automatische Migration**: Beim ersten Start nach dem Update werden vorhandene Klartext-Credentials transparent in den Credential Manager übernommen und aus der JSON-Datei entfernt.
- **Fallback**: Wenn keyring zur Laufzeit nicht verfügbar ist (z. B. fehlende Backend-Discovery), bleibt die App lauffähig – Credentials werden dann nur im laufenden Prozess gehalten und eine Warnung landet im Log.

### Robustheit
- **Globaler Crash-Handler**: unbehandelte Exceptions im Haupt-Thread, in Worker-Threads UND in Tkinter-Callbacks landen jetzt mit vollständigem Stack-Trace im `gateway.log` und zeigen dem Nutzer einen Dialog mit "Log öffnen"-Button — statt stiller Abstürze oder nackter Tk-Fehlerboxen.
- **Settings-Schicht ausgelagert** in `pdf_gateway/settings.py` mit:
  - **Schema-Versionierung** (`_schema_version`-Feld) für saubere Future-Migrationen.
  - **Repair-Pfad**: kaputtes JSON wird zur Seite gelegt (`.broken-<ts>`) und Defaults werden geladen, statt die App crashen zu lassen.
- **Single-Instance-Lock**: ein zweiter Start derselben App fokussiert das vorhandene Fenster und beendet sich selbst, statt parallele Instanzen mit denselben Temp-Files zu erlauben. Lock-Datei mit PID; Stale-Locks werden automatisch erkannt und überschrieben.

### Build
- `keyring` und seine Windows-Backends explizit ins PyInstaller-Bundle aufgenommen.

---

## [1.2.0] — 2026-05-26

### Geändert (Architektur)
- **Code in Module aufgeteilt**: `pdf-gateway.py` ist jetzt ein schlanker Entry-Point. Die eigentliche Logik liegt in einem `pdf_gateway`-Package mit fokussierten Modulen (`constants`, `paths`, `logging_setup`, `util`, `image_ops`, `pdf_ops`, `widgets`, `editor_window`, `reorder_window`, `file_tile`, `app`).
- **Type Hints und Docstrings** auf den öffentlichen Funktionen und Klassen ergänzt.
- **MichaDialog → InfoDialog** umbenannt (semantischerer Name); alter Name bleibt als Alias erhalten.
- **`__version__` als Single Source of Truth** in `pdf_gateway/__init__.py`. build.ps1 liest die Version dort aus.
- **`README.md` und `CHANGELOG.md`** angelegt.

### Sonstiges
- Keine funktionalen Änderungen für den Nutzer. Verhalten, UI und Workflows bleiben identisch zu 1.1.0.

---

## [1.1.0] — 2026-05-26

### Hinzugefügt
- **Smart-Export** für hybride PDFs: bei vorhandenem Text-Layer (≥ 50 Zeichen/Seite Durchschnitt) wird das PDF NICHT komplett rasterisiert. Stattdessen werden nur übergroße eingebettete Bilder (> 10 Mio. Pixel) per `page.replace_image` heruntersampled. Text-Layer, Metadaten und Struktur bleiben erhalten — Paperless kann den Inhalt im Volltext ohne OCR durchsuchen.
- **Adaptiver Zoom** im Raster-Export-Pfad: pro Seite wird der Zoom dynamisch reduziert, damit die resultierende Pixmap `MAX_EXPORT_PIXELS` (4 Mio.) nicht überschreitet. Schützt Paperless' OCR vor `DecompressionBombError`.
- **File-Logger** unter `~/Documents/MA-PDF Gateway/gateway.log`. Alle bisherigen `except: pass` durch explizites `except Exception: logger.exception(...)` ersetzt — Diagnosen sind jetzt nachvollziehbar.
- **Partial-Success beim Upload**: nur erfolgreich übertragene Dateien werden aus der Liste entfernt, fehlgeschlagene bleiben für einen Wiederholungsversuch erhalten. Vorher: alle Dateien wurden gelöscht, sobald mindestens eine durchging.
- **Versionsanzeige** im Fenstertitel und im Header.

### Geändert
- **Pillow's `MAX_IMAGE_PIXELS`** auf 1 Mrd. hochgesetzt — damit ungewöhnliche Eingaben die App nicht selbst zum Absturz bringen. Adaptive-Zoom-Logik sorgt dafür, dass wir intern nie nahe an dieses Limit kommen.
- **`get_compressed_pdf_bytes`**: RGBA und Paletten-Bilder werden sauber auf weißem Hintergrund komponiert. Stiller Fallback auf `img2pdf.convert(image_path)` entfernt.
- **TXT→PDF**: Zeilenumbruch via `textwrap`, statt rechts aus der Seite herauszulaufen.
- **`MiniPDFEditor.save_pdf`**: Temp-Filename mit `uuid4` statt `HHMMSS` — keine Kollisionen mehr bei Sub-Sekunden-Speichervorgängen.
- **KI-Prompt**: gültiges JSON-Schema mit doppelten Quotes — Gemini liefert konsistenter valides JSON.
- **Settings-Datei**: nach dem Schreiben mit `chmod 0o600` (best effort auf Windows).
- **Magic Numbers** (A4-Maße, DPI, Aspekt-Toleranzen, Thumbnail-Größen) in benannte Konstanten verschoben.
- **Token-Header**: verschachteltes f-String-Quoting beim Auth-Header entschärft.

### Build
- **PyInstaller-spec** angelegt (`pdf-gateway.spec`)
- **Inno-Setup-Skript** (`installer.iss`): Per-User-Installation in `%LOCALAPPDATA%\Programs\MA-PDF Gateway` — kein Admin nötig, kein UAC-Prompt.
- **`build.ps1`**: erzeugt EXE und Installer in einem Lauf, zieht Version automatisch aus dem Quellcode.
- Schwere ML/CUDA-Dependencies (`torch`, `bitsandbytes`, `transformers`, `cv2`, `scipy`, `sklearn`, `pandas` …) aus dem Bundle ausgeschlossen — Installer schrumpft von ~600 MB auf ~52 MB.

---

## [1.0.0] — vor Mai 2026

Initiale Version mit Drag&Drop-Import, A4-Normalisierung, KI-Klassifizierung,
Bildoptimierung, Seiten-Editor, Mini-PDF-Editor und Paperless-Upload.
