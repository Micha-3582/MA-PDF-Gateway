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
    MAX_SAFE_IMAGE_PIXELS,
    PT_PER_INCH,
    SMART_MAX_EFFECTIVE_DPI,
    SMART_TARGET_DPI,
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


class UnsupportedImageError(Exception):
    """Ein übergroßes Bild hat Eigenschaften, die wir nicht sicher
    verkleinern können (z.B. Stencil-/Color-Key-Maske). Der Aufrufer fällt
    dann auf den Raster-Export zurück."""


def shrink_oversized_images(
    doc: fitz.Document,
    jpeg_quality: int = 75,
    max_dpi: int = SMART_MAX_EFFECTIVE_DPI,
    target_dpi: int = SMART_TARGET_DPI,
    max_pixels: int = MAX_SAFE_IMAGE_PIXELS,
) -> int:
    """Rechnet übergroße eingebettete Bilder in-place herunter (Text-Layer
    und Seitenstruktur bleiben unangetastet).

    Maßgeblich ist die *effektive Auflösung*: Pixel geteilt durch die Größe,
    in der das Bild auf der Seite tatsächlich erscheint. Ein 3x1 cm großes
    Logo mit 11396x3983 Pixeln (~8900 dpi) wird so auf ~300 dpi (383x134 px)
    reduziert, statt wie früher nur stur auf 10 Mio. Pixel. Zusätzlich gilt
    weiterhin die absolute Obergrenze ``max_pixels``.

    Die Transparenzmaske (SMask) bleibt erhalten, wird mitskaliert und als
    eigenes Objekt neu angelegt (ein evtl. geteiltes Original bleibt
    unverändert). Das Basisbild wird als JPEG neu geschrieben.

    Returns:
        Anzahl der verkleinerten Bilder.

    Raises:
        UnsupportedImageError: übergroßes Bild mit Stencil-/Color-Key-Maske.
        Exception: bei jedem anderen Fehler beim Dekodieren/Schreiben – der
            Aufrufer soll dann auf Raster-Export zurückfallen.
    """
    # xref -> (Breite px, Höhe px, SMask-xref)
    images: dict[int, tuple[int, int, int]] = {}
    # xref -> längste dargestellte Kante in pt (über alle Seiten)
    placed_pt: dict[int, float] = {}

    for page in doc:
        for item in page.get_images(full=True):
            images.setdefault(item[0], (item[2], item[3], item[1]))
        for info in page.get_image_info(xrefs=True):
            xref = info.get("xref", 0)
            if not xref:
                continue
            x0, y0, x1, y1 = info["bbox"]
            side = max(x1 - x0, y1 - y0)
            placed_pt[xref] = max(placed_pt.get(xref, 0.0), side)

    shrunk = 0
    for xref, (w, h, smask) in images.items():
        px = w * h
        scale = 1.0
        side_pt = placed_pt.get(xref, 0.0)
        eff_dpi = max(w, h) / (side_pt / PT_PER_INCH) if side_pt >= 1.0 else 0.0

        if eff_dpi > max_dpi:
            scale = min(scale, target_dpi / eff_dpi)
        if px > max_pixels:
            scale = min(scale, (max_pixels / px) ** 0.5)
        if scale >= 1.0:
            continue

        # Stencil-/Color-Key-Masken lassen sich nach dem Neukodieren nicht
        # mehr korrekt darstellen -> lieber sauber auf Raster ausweichen.
        if doc.xref_get_key(xref, "ImageMask")[1] == "true" or doc.xref_get_key(xref, "Mask")[0] != "null":
            raise UnsupportedImageError(f"xref {xref}: Stencil-/Color-Key-Maske")

        new_w = max(1, round(w * scale))
        new_h = max(1, round(h * scale))

        pix = fitz.Pixmap(doc, xref)
        if pix.alpha:
            pix = fitz.Pixmap(pix, 0)  # Alpha-Kanal verwerfen, Maske kommt aus SMask
        if pix.colorspace is None or pix.colorspace.n not in (1, 3):
            pix = fitz.Pixmap(fitz.csRGB, pix)  # CMYK & Co. -> RGB
        small = fitz.Pixmap(pix, new_w, new_h, None)
        del pix

        new_mask: fitz.Pixmap | None = None
        if smask:
            mask = fitz.Pixmap(doc, smask)
            new_mask = fitz.Pixmap(mask, new_w, new_h, None)
            del mask
            # Komplett deckende Maske bringt nichts -> weglassen
            if new_mask.samples.count(255) == len(new_mask.samples):
                new_mask = None

        jpeg = small.tobytes("jpeg", jpg_quality=jpeg_quality)
        del small

        doc.update_stream(xref, jpeg, new=False, compress=False)
        doc.xref_set_key(xref, "Filter", "/DCTDecode")
        doc.xref_set_key(xref, "DecodeParms", "null")
        doc.xref_set_key(xref, "Decode", "null")
        doc.xref_set_key(xref, "Width", str(new_w))
        doc.xref_set_key(xref, "Height", str(new_h))
        doc.xref_set_key(xref, "BitsPerComponent", "8")
        # ColorSpace passend zum JPEG (Graustufen bleiben Graustufen)
        jpeg_gray = (fitz.Pixmap(jpeg).colorspace.n == 1)
        doc.xref_set_key(xref, "ColorSpace", "/DeviceGray" if jpeg_gray else "/DeviceRGB")

        if new_mask is not None:
            sm_xref = doc.get_new_xref()
            doc.update_object(
                sm_xref,
                f"<</Type/XObject/Subtype/Image/ColorSpace/DeviceGray"
                f"/BitsPerComponent 8/Width {new_w}/Height {new_h}>>",
            )
            doc.update_stream(sm_xref, new_mask.samples, new=False, compress=True)
            doc.xref_set_key(xref, "SMask", f"{sm_xref} 0 R")
        else:
            doc.xref_set_key(xref, "SMask", "null")

        shrunk += 1
        logger.info(
            "Bild xref=%d verkleinert: %dx%d (%.1f MP, eff. %.0f dpi) -> %dx%d (%s)",
            xref, w, h, px / 1e6, eff_dpi, new_w, new_h,
            "mit Transparenz" if new_mask is not None else "ohne Transparenz",
        )

    return shrunk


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
