"""Zentrale Logger-Initialisierung.

Wird einmalig beim App-Start importiert. Schreibt in
``~/Documents/MA-PDF Gateway/gateway.log`` und liefert ein konfiguriertes
Logger-Objekt unter dem Namen ``PDFGateway``, das alle Module verwenden.
"""
from __future__ import annotations

import logging

from .paths import LOG_FILE


def _configure() -> logging.Logger:
    logging.basicConfig(
        filename=LOG_FILE,
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        encoding="utf-8",
    )
    return logging.getLogger("PDFGateway")


logger: logging.Logger = _configure()
