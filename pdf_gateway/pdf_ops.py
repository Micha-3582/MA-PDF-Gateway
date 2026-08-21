"""PDF-Operationen: A4-Normalisierung, adaptive Render-Matrix,
Bild->PDF-Konvertierung und TXT->PDF-Konvertierung.

Diese Funktionen sind bewusst frei von UI-Abhängigkeiten, damit sie sowohl
aus dem Hauptfenster als auch aus dem Reorder-/Editor-Fenster heraus
verwendbar sind und sich auch unit-testen lassen.
"""
from __future__ import annotations

import io
import textwrap

import fitz
import img2pdf
from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from .constants import (
    A4_ASPECT_MAX,
    A4_ASPECT_MIN,
    A4_HEIGHT_PT,
    A4_MIN_HEIGHT_PT,
    A4_MIN_WIDTH_PT,
    A4_WIDTH_PT,
    EXPORT_DPI,
    MAX_EXPORT_PIXELS,
    PT_PER_INCH,
)
from .logging_setup import logger


def normalize_pdf_to_a4(input_pdf: str, output_pdf: str) -> None:
    """Normalisiert eingehende PDFs auf A4 (sofern Seiten A4-proportional und
    groß genug sind). Nicht-A4-Seiten werden unverändert übernommen.
    """
    doc = fitz.open(input_pdf)
    new_doc = fitz.open()

    for i in range(len(doc)):
        page = doc[i]
        rect = page.rect
        w, h = rect.width, rect.height
        is_portrait = h >= w

        curr_w = w if is_portrait else h
        curr_h = h if is_portrait else w

        aspect = curr_h / curr_w if curr_w > 0 else 1

        is_a4_proportions = A4_ASPECT_MIN <= aspect <= A4_ASPECT_MAX
        is_large_enough = curr_w >= A4_MIN_WIDTH_PT and curr_h >= A4_MIN_HEIGHT_PT

        if is_a4_proportions and is_large_enough:
            target_w, target_h = (A4_WIDTH_PT, A4_HEIGHT_PT) if is_portrait else (A4_HEIGHT_PT, A4_WIDTH_PT)
            new_page = new_doc.new_page(width=target_w, height=target_h)
            new_page.show_pdf_page(new_page.rect, doc, i, keep_proportion=False)
        else:
            new_doc.insert_pdf(doc, from_page=i, to_page=i)

    new_doc.save(output_pdf)
    new_doc.close()
    doc.close()


def calculate_safe_matrix(
    page_rect: fitz.Rect,
    target_dpi: int = EXPORT_DPI,
    max_pixels: int = MAX_EXPORT_PIXELS,
) -> fitz.Matrix:
    """Liefert eine ``fitz.Matrix`` mit Ziel-DPI, reduziert den Zoom aber
    automatisch, falls die resultierende Pixmap ``max_pixels`` überschreiten
    würde.

    Hintergrund: Manche Scanner produzieren PDF-Seiten mit absurden
    Page-Rect-Größen (z.B. 8000x11000 pt). Ein fixer 150-DPI-Zoom würde dann
    Pixmaps mit hunderten Millionen Pixeln erzeugen, was Paperless' OCR mit
    ``DecompressionBombError`` ablehnt. Diese Funktion skaliert den Zoom so,
    dass pro Seite max. ``max_pixels`` Pixel herauskommen.
    """
    w_pt, h_pt = page_rect.width, page_rect.height
    if w_pt <= 0 or h_pt <= 0:
        return fitz.Matrix(1, 1)

    zoom = target_dpi / PT_PER_INCH
    projected_pixels = (w_pt * zoom) * (h_pt * zoom)

    if projected_pixels > max_pixels:
        scale = (max_pixels / projected_pixels) ** 0.5
        zoom *= scale
        logger.info(
            "Adaptive Zoom-Reduktion: Page %sx%s pt -> Zoom %.3f (sonst %d Pixel)",
            round(w_pt, 1), round(h_pt, 1), zoom, int(projected_pixels)
        )

    return fitz.Matrix(zoom, zoom)


def get_compressed_pdf_bytes(image_path: str, quality: int = 75) -> bytes:
    """Liest ein Bild, konvertiert es nach RGB (inkl. Alpha-Composite auf Weiß),
    skaliert es auf max. 300-DPI-A4 und gibt das Resultat als PDF-Bytes
    zurück.

    Fehler werden NICHT stillschweigend abgefangen – der vorherige Fallback
    auf ``img2pdf.convert(image_path)`` konnte z.B. bei RGBA-PNGs scheitern
    und den eigentlichen Fehler verschleiern. Der Aufrufer behandelt
    Exceptions.
    """
    with Image.open(image_path) as img:
        if img.mode == "RGBA":
            background = Image.new("RGB", img.size, (255, 255, 255))
            background.paste(img, mask=img.split()[3])
            img = background
        elif img.mode == "P":
            img = img.convert("RGBA")
            background = Image.new("RGB", img.size, (255, 255, 255))
            background.paste(img, mask=img.split()[3])
            img = background
        else:
            img = img.convert("RGB")

        img.thumbnail((2480, 3508), Image.LANCZOS)
        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", quality=quality, optimize=True, dpi=(150, 150))
        return img2pdf.convert(buffer.getvalue())


def convert_text_to_pdf(txt_path: str, pdf_path: str) -> None:
    """Konvertiert eine TXT-Datei in ein A4-PDF mit Zeilenumbruch."""
    c = canvas.Canvas(pdf_path, pagesize=A4)
    width, height = A4
    margin_x, margin_y = 50, 50
    font_name, font_size = "Helvetica", 10
    avg_char_width = font_size * 0.5
    max_chars_per_line = max(20, int((width - 2 * margin_x) / avg_char_width))

    text_obj = c.beginText(margin_x, height - margin_y)
    text_obj.setFont(font_name, font_size)

    try:
        with open(txt_path, "r", encoding="utf-8", errors="replace") as f:
            for raw_line in f:
                stripped = raw_line.rstrip("\n\r")
                wrapped_lines = textwrap.wrap(stripped, width=max_chars_per_line) or [""]
                for wrapped in wrapped_lines:
                    text_obj.textLine(wrapped)
                    if text_obj.getY() < margin_y:
                        c.drawText(text_obj)
                        c.showPage()
                        text_obj = c.beginText(margin_x, height - margin_y)
                        text_obj.setFont(font_name, font_size)
        c.drawText(text_obj)
        c.save()
    except Exception:
        logger.exception("TXT->PDF Konvertierung fehlgeschlagen: %s", txt_path)
        raise
