"""Eine Datei-Kachel im Hauptraster: Vorschau, Editor-Button, Entfernen,
Umbenennen, Kategorie-Auswahl."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Callable

import fitz
from PIL import Image, ImageTk

from .constants import CATEGORIES, TILE_H, TILE_RENDER_ZOOM, TILE_W
from .logging_setup import logger
from .util import sanitize_filename


class FileTile(tk.Frame):
    """Eine Kachel im Hauptraster, die genau ein Dokument repräsentiert."""

    def __init__(
        self,
        master: tk.Misc,
        file_data: dict[str, Any],
        is_selected: bool,
        select_cb: Callable[[str, tk.Event | None], None],
        remove_cb: Callable[[str], None],
        edit_cb: Callable[[dict[str, Any]], None],
        category_cb: Callable[[str, str], None] | None = None,
    ) -> None:
        # Wird mit (Pfad, neue Kategorie) aufgerufen, wenn der Nutzer die
        # Kategorie von Hand wählt. Die App wendet sie dann auf alle
        # markierten Dateien an. Ohne Callback gilt sie nur für diese Kachel.
        self._category_cb = category_cb
        self.file_data = file_data
        self.file_path = file_data["path"]
        # Page count cachen – wird in set_selected() für die Border-Farbe
        # erneut gebraucht, dabei muss das PDF nicht ein zweites Mal geöffnet
        # werden.
        self._p_count = 0
        try:
            with fitz.open(self.file_path) as d:
                self._p_count = len(d)
        except Exception:
            logger.exception("PDF-Seitenanzahl konnte nicht ermittelt werden: %s", self.file_path)

        border = self._border_color(is_selected)
        super().__init__(master, bg="white", highlightbackground=border, highlightthickness=3, padx=5, pady=5)

        img = self.get_preview(self.file_path)
        lbl = tk.Label(self, image=img, bg="white")
        lbl.pack()
        self.image = img
        lbl.bind("<Button-1>", lambda e: select_cb(self.file_path, e))
        self.bind("<Button-1>", lambda e: select_cb(self.file_path, e))

        if self._p_count >= 1:
            tk.Button(
                self, text="📑 Editor", bg="#0078d7", fg="white",
                font=("Segoe UI", 8, "bold"), bd=0, relief="flat", cursor="hand2",
                activebackground="#005a9e", activeforeground="white",
                command=lambda: edit_cb(self.file_data),
            ).place(relx=0.0, rely=0.0, anchor="nw")

        tk.Button(
            self, text="✕", bg="#ff4d4d", fg="white",
            font=("Segoe UI", 8, "bold"), bd=0, relief="flat", cursor="hand2",
            activebackground="#c82333", activeforeground="white",
            command=lambda: remove_cb(self.file_path),
        ).place(relx=1.0, rely=0.0, anchor="ne")

        self.ent_name = tk.Entry(self, font=("Segoe UI", 9), bd=1, relief="solid")
        self.ent_name.insert(0, file_data["suggested_name"])
        self.ent_name.pack(fill="x", pady=2)
        self.ent_name.bind("<KeyRelease>", self.update_data)

        self.cat_cb = ttk.Combobox(self, values=CATEGORIES, state="readonly", font=("Segoe UI", 8))
        self.cat_cb.set(file_data["cat"])
        self.cat_cb.pack(fill="x", pady=2)
        self.cat_cb.bind("<<ComboboxSelected>>", self.sync_cat)

    def update_data(self, e: tk.Event | None = None) -> None:
        self.file_data["suggested_name"] = self.ent_name.get()

    def sync_cat(self, e: tk.Event) -> None:
        new_cat = self.cat_cb.get()
        if new_cat == CATEGORIES[0]:
            return
        if self._category_cb is not None:
            self._category_cb(self.file_path, new_cat)
        else:
            self.apply_category(new_cat)

    def apply_category(self, new_cat: str) -> None:
        """Setzt die Kategorie dieser Kachel und tauscht das Präfix im
        Dateinamen aus (``Kategorie_-_Rest``)."""
        curr = self.ent_name.get()
        new_name = f"{new_cat}_-_" + (curr.split("_-_", 1)[1] if "_-_" in curr else curr)
        self.ent_name.delete(0, tk.END)
        self.ent_name.insert(0, sanitize_filename(new_name))
        self.cat_cb.set(new_cat)
        self.file_data["cat"] = new_cat
        self.file_data["suggested_name"] = self.ent_name.get()

    def _border_color(self, is_selected: bool) -> str:
        if is_selected:
            return "#0078d7"
        return "#FFD700" if self._p_count > 1 else "#ccc"

    def set_selected(self, is_selected: bool) -> None:
        """Aktualisiert nur die Border-Farbe – ohne Neu-Render der Vorschau."""
        try:
            self.config(highlightbackground=self._border_color(is_selected))
        except tk.TclError:
            # Widget wurde inzwischen zerstört – egal
            pass

    def sync_from_data(self) -> None:
        """Synchronisiert Entry/Combobox mit dem (ggf. extern geänderten)
        ``file_data``. Wird nach KI-Analyse pro Tile aufgerufen, statt das
        ganze Raster neu zu bauen."""
        try:
            new_name = self.file_data.get("suggested_name", "")
            if self.ent_name.get() != new_name:
                self.ent_name.delete(0, tk.END)
                self.ent_name.insert(0, new_name)
            new_cat = self.file_data.get("cat", CATEGORIES[0])
            if self.cat_cb.get() != new_cat:
                self.cat_cb.set(new_cat)
        except tk.TclError:
            pass

    def get_preview(self, path: str) -> ImageTk.PhotoImage:
        try:
            doc = fitz.open(path)
            page = doc.load_page(0)
            pix = page.get_pixmap(matrix=fitz.Matrix(TILE_RENDER_ZOOM, TILE_RENDER_ZOOM))
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            doc.close()
            canv = Image.new("RGB", (TILE_W, TILE_H), (255, 255, 255))
            img.thumbnail((TILE_W, TILE_H))
            canv.paste(img, ((TILE_W - img.width) // 2, (TILE_H - img.height) // 2))
            return ImageTk.PhotoImage(canv)
        except Exception:
            logger.exception("Kachel-Vorschau fehlgeschlagen: %s", path)
            return ImageTk.PhotoImage(Image.new("RGB", (TILE_W, TILE_H), color="#eee"))
