"""Bildoptimierung (Anti-Grauschleier) für Scan-/Foto-PDFs."""
from __future__ import annotations

from PIL import Image, ImageEnhance, ImageOps


def enhance_document_image(img: Image.Image, intensity: int = 60) -> Image.Image:
    """Wertet ein Dokument-Bild gegen Grauschleier auf.

    Schritte (in fester Reihenfolge):
      1. Auto-Kontrast (Schwarz-/Weißpunkt nachschärfen, Cutoff 0.5)
      2. Kontrast leicht anheben (Faktor 1.1)
      3. Helligkeit leicht anheben (Faktor 1.05)
      4. Hellgrau (>235) hart auf Weiß ziehen (Whitebalance gegen Grauschleier)

    Über ``intensity`` (0..100) kann der Effekt linear zwischen Original und
    vollem Effekt geblendet werden. 0 = unverändert, 100 = voller Effekt.
    """
    if intensity <= 0:
        return img

    enhanced = ImageOps.autocontrast(img, cutoff=0.5)
    enhanced = ImageEnhance.Contrast(enhanced).enhance(1.1)
    enhanced = ImageEnhance.Brightness(enhanced).enhance(1.05)
    enhanced = enhanced.point(lambda p: 255 if p > 235 else p)

    if intensity >= 100:
        return enhanced

    alpha = intensity / 100.0
    return Image.blend(img, enhanced, alpha)
