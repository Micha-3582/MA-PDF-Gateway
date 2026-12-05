"""MA-PDF Gateway – PDF-Vorverarbeitung und Upload zu Paperless-ngx.

Dieses Paket bündelt die App in fokussierte Module:
    paths           - Verzeichnisstruktur (Settings, Temp, Log, Resource-Pfade)
    logging_setup   - File-Logger initialisieren
    constants       - DPI-Limits, A4-Maße, Kategorien, Pixel-Caps
    util            - kleine Helper (Datum, Filename, Window-Zentrierung)
    image_ops       - Bildoptimierung (Anti-Grauschleier)
    pdf_ops         - PDF-Hilfen (A4-Normalisierung, adaptive Zoom-Matrix,
                      Bild->PDF, TXT->PDF)
    widgets         - Basis-UI: InfoDialog, LoadingSpinner, ToolTip, apply_icon
    editor_window   - Mini-PDF-Editor (Stempel/Unterschrift/Text einfügen)
    reorder_window  - Seiten-Editor (umordnen, rotieren, optimieren, löschen)
    file_tile       - eine Datei-Kachel im Hauptraster
    ai              - KI-Klassifizierung (Ollama lokal oder Gemini)
    app             - Hauptfenster und Workflow-Logik
"""

__version__ = "1.8.0"
__all__ = ["__version__"]
