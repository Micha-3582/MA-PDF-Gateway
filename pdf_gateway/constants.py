"""Anwendungsweite Konstanten.

Stellt sicher, dass DPI-/Pixel-Limits, A4-Maße und UI-Tuning-Werte an einer
einzigen Stelle stehen. Wer einen Magic-Number-Wert anpassen will, ändert ihn
hier – nicht verstreut in der Codebase.
"""
from __future__ import annotations

from PIL import Image

# --- A4 in PDF-Punkten ---
A4_WIDTH_PT: float = 595.28
A4_HEIGHT_PT: float = 841.89
A4_ASPECT_MIN: float = 1.25
A4_ASPECT_MAX: float = 1.60
A4_MIN_WIDTH_PT: int = 450
A4_MIN_HEIGHT_PT: int = 600

# --- Rendering ---
PT_PER_INCH: float = 72.0
EXPORT_DPI: int = 150              # Ziel-DPI für finalen PDF-Export
EDIT_RENDER_ZOOM: float = 2.0      # Zoom-Faktor für Editor-/Lupe-Vorschau
THUMB_RENDER_ZOOM: float = 0.4     # Zoom-Faktor für Thumbnails im Seiten-Editor
TILE_RENDER_ZOOM: float = 0.2      # Zoom-Faktor für Kacheln im Hauptfenster

# --- Pixel-Caps ---
# Cap pro gerasterte Seite – schützt Paperless/OCR vor DecompressionBomb-Fehlern.
# (Paperless lehnt > 500M Pixel ab, Pillow default ist 89M. 150 DPI A4 = ~2.17M Pixel.)
MAX_EXPORT_PIXELS: int = 4_000_000

# A4 @ 150 DPI Ziel-Pixelmaße für den Export
EXPORT_A4_LONG_PX: int = 1754
EXPORT_A4_SHORT_PX: int = 1240

# --- Smart-Export ---
# Ab so viel Text pro Seite (Durchschnitt) versuchen wir den Text-Layer zu
# erhalten statt zu rasterisieren. Lohnabrechnungen/Rechnungen haben i.d.R.
# weit mehr als 100 Zeichen, reine Scan-PDFs haben 0.
SMART_MIN_TEXT_PER_PAGE: int = 50

# Obergrenze pro eingebettetem Bild im Smart-Modus. Bilder größer als das
# werden heruntersampled, damit Paperless' OCR-Pipeline nicht in
# DecompressionBomb läuft. 10M Pixel reicht für 300-DPI-A4-Vollbilder
# (2480x3508 = 8.7M).
MAX_SAFE_IMAGE_PIXELS: int = 10_000_000

# Effektive Auflösung eines eingebetteten Bildes = Pixel / tatsächliche
# Darstellungsgröße auf der Seite. Typischer Fall: ein Firmenlogo von 3x1 cm,
# das mit 11396x3983 Pixeln (~8900 dpi) eingebettet ist. Entpackt braucht das
# >150 MB RAM pro Seite und lässt den Paperless-Worker per SIGKILL sterben,
# obwohl die Datei nur <1 MB groß ist. Bilder über SMART_MAX_EFFECTIVE_DPI
# werden daher auf SMART_TARGET_DPI heruntergerechnet (Hysterese, damit
# unkritische Bilder nicht unnötig neu komprimiert werden).
SMART_MAX_EFFECTIVE_DPI: int = 400
SMART_TARGET_DPI: int = 300

# --- UI-Maße ---
THUMB_W: int = 300
THUMB_H: int = 420
TILE_W: int = 150
TILE_H: int = 180

# Pillow's eingebauter Bomb-Schutz mag manche Scanner-PDFs nicht.
# Unsere adaptive Zoom-Logik (siehe pdf_ops.calculate_safe_matrix) sorgt
# dafür, dass wir intern niemals nahe an dieses Limit kommen – wir setzen
# es aber sicherheitshalber defensiv hoch.
Image.MAX_IMAGE_PIXELS = 1_000_000_000

# --- Domänen-Daten ---
CATEGORIES: list[str] = [
    "--- Kategorie wählen ---",
    "Gewerbe", "Steuern", "Beruf", "Ausbildung", "Rechnung", "Versicherung",
    "Energie", "Gesundheit", "Schule", "Privat", "Hobby", "Anleitungen",
    "Information", "Tanken", "Kochrezepte", "Zertifikate",
]
