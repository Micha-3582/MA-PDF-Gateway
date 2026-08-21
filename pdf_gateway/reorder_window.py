"""Seiten-Editor: visuelle Sortierung, Rotation, Bildoptimierung und
Einzel-Seiten-Extraktion eines Multi-Page-PDFs.
"""
from __future__ import annotations

import io
import os
import tkinter as tk
import uuid
from typing import Any, Callable

import fitz
from PIL import Image, ImageTk

from .constants import (
    EDIT_RENDER_ZOOM,
    THUMB_H,
    THUMB_RENDER_ZOOM,
    THUMB_W,
)
from .editor_window import MiniPDFEditor
from .image_ops import enhance_document_image
from .logging_setup import logger
from .paths import TEMP_DIR
from .util import center_window_on_screen, sanitize_filename
from .widgets import InfoDialog, apply_icon


class VisualReorderWindow(tk.Toplevel):
    """Seiten-Editor – ein Toplevel-Fenster, das die Seiten einer
    PDF-Datei als Thumbnails listet und Aktionen je Seite anbietet
    (Hoch/Runter, Rotation, Editor öffnen, Optimieren, Lupe, Löschen).
    """

    def __init__(
        self,
        parent: tk.Misc,
        file_data: dict[str, Any],
        callback: Callable[[], None],
        extract_callback: Callable[[str, str], None],
    ) -> None:
        super().__init__(parent)
        self.main_app = parent
        self.title("Seiten-Editor")
        self.geometry("620x850")
        apply_icon(self)
        self.pdf_path: str = file_data["path"]
        self.parent_data = file_data
        self.callback = callback
        self.extract_callback = extract_callback
        self.pages_data: list[dict[str, Any]] = []
        self.pending_extractions: list[dict[str, Any]] = []
        self.mini_editor_win: tk.Toplevel | None = None

        container = tk.Frame(self)
        container.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(container, bg="#f0f0f0", highlightthickness=0)
        self.scrollbar = tk.Scrollbar(container, orient="vertical", command=self.canvas.yview)
        self.scroll_frame = tk.Frame(self.canvas, bg="#f0f0f0")
        self.canvas.create_window((0, 0), window=self.scroll_frame, anchor="nw", tags="frame")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.bind("<Enter>", lambda _: self.canvas.bind_all("<MouseWheel>", self._on_mousewheel))
        self.canvas.bind("<Leave>", lambda _: self.canvas.unbind_all("<MouseWheel>"))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfig("frame", width=e.width))

        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        self.load_pdf_pages()
        self.draw_pages()
        tk.Button(
            self, text="ÄNDERUNGEN SPEICHERN", bg="#28a745", fg="white",
            font=("Segoe UI", 12, "bold"), pady=15, bd=0, relief="flat", cursor="hand2",
            activebackground="#218838", activeforeground="white",
            command=self.save_and_close,
        ).pack(fill="x")
        # Esc schließt das Fenster ohne Speichern
        self.bind("<Escape>", lambda _e: self.destroy())
        center_window_on_screen(self)

    def _on_mousewheel(self, event: tk.Event) -> None:
        bbox = self.canvas.bbox("all")
        if not bbox:
            return
        content_height = bbox[3] - bbox[1]
        visible_height = self.canvas.winfo_height()
        if content_height > visible_height:
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _create_thumbnail(self, raw_img: Image.Image, rotation: int) -> ImageTk.PhotoImage:
        rotated = raw_img.rotate(-rotation, expand=True, fillcolor=(255, 255, 255))
        canvas_img = Image.new("RGB", (THUMB_W, THUMB_H), (255, 255, 255))
        rotated.thumbnail((THUMB_W, THUMB_H))
        canvas_img.paste(rotated, ((THUMB_W - rotated.width) // 2, (THUMB_H - rotated.height) // 2))
        return ImageTk.PhotoImage(canvas_img)

    def load_pdf_pages(self) -> None:
        try:
            doc = fitz.open(self.pdf_path)
            metadata = self.parent_data.get("page_metadata", [])
            baked_states = self.parent_data.get("enhanced_pages", {})
            do_opt = self.main_app.api_settings.get("auto_optimize", True)
            opt_intensity = int(self.main_app.api_settings.get("opt_intensity", 60))

            for i in range(len(doc)):
                page = doc.load_page(i)
                pix = page.get_pixmap(matrix=fitz.Matrix(THUMB_RENDER_ZOOM, THUMB_RENDER_ZOOM))
                raw_img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                orig = metadata[i] if i < len(metadata) else "Scan"

                is_baked = baked_states.get(str(i), False) or baked_states.get(i, False)

                if do_opt and not is_baked:
                    preview_img = enhance_document_image(raw_img, intensity=opt_intensity)
                else:
                    preview_img = raw_img

                tk_img = self._create_thumbnail(preview_img, 0)

                self.pages_data.append({
                    "index": i, "raw_img": raw_img, "preview_img": preview_img, "img": tk_img,
                    "orig_name": orig, "rotation": 0,
                    "session_enhanced": False, "baked_enhanced": is_baked,
                })
            doc.close()
        except Exception:
            logger.exception("PDF-Seiten konnten nicht geladen werden: %s", self.pdf_path)
            InfoDialog(self, "Fehler", "Die PDF-Seiten konnten nicht geladen werden.", True)

    def open_mini_editor(self, index: int) -> None:
        if self.mini_editor_win and self.mini_editor_win.winfo_exists():
            self.mini_editor_win.lift()
            return

        def on_editor_saved() -> None:
            doc = fitz.open(self.pdf_path)
            pix = doc.load_page(self.pages_data[index]["index"]).get_pixmap(
                matrix=fitz.Matrix(THUMB_RENDER_ZOOM, THUMB_RENDER_ZOOM)
            )
            self.pages_data[index]["raw_img"] = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            doc.close()

            do_opt = self.main_app.api_settings.get("auto_optimize", True)
            opt_intensity = int(self.main_app.api_settings.get("opt_intensity", 60))
            is_baked = self.pages_data[index]["baked_enhanced"]

            if self.pages_data[index]["session_enhanced"] or (do_opt and not is_baked):
                self.pages_data[index]["preview_img"] = enhance_document_image(
                    self.pages_data[index]["raw_img"], intensity=opt_intensity
                )
            else:
                self.pages_data[index]["preview_img"] = self.pages_data[index]["raw_img"]

            self.pages_data[index]["img"] = self._create_thumbnail(
                self.pages_data[index]["preview_img"], self.pages_data[index]["rotation"]
            )
            self.draw_pages()

        do_opt = self.main_app.api_settings.get("auto_optimize", True)
        is_baked = self.pages_data[index]["baked_enhanced"]
        apply_opt = self.pages_data[index]["session_enhanced"] or (do_opt and not is_baked)

        self.mini_editor_win = MiniPDFEditor(
            self, self.pdf_path, self.pages_data[index]["index"], on_editor_saved, apply_opt=apply_opt
        )

    def enhance_page(self, index: int) -> None:
        p = self.pages_data[index]
        if p["baked_enhanced"]:
            return

        if p["session_enhanced"]:
            p["session_enhanced"] = False
            p.pop("enhanced_img", None)
            p["preview_img"] = p["raw_img"]
            p["img"] = self._create_thumbnail(p["preview_img"], p["rotation"])
        else:
            doc = fitz.open(self.pdf_path)
            page = doc.load_page(p["index"])

            zoom = 200.0 / 72.0
            mat = fitz.Matrix(zoom, zoom)
            high_pix = page.get_pixmap(matrix=mat)
            high_img = Image.frombytes("RGB", [high_pix.width, high_pix.height], high_pix.samples)
            doc.close()

            opt_intensity = int(self.main_app.api_settings.get("opt_intensity", 60))
            p["enhanced_img"] = enhance_document_image(high_img, intensity=opt_intensity)
            p["preview_img"] = enhance_document_image(p["raw_img"], intensity=opt_intensity)
            p["session_enhanced"] = True
            p["img"] = self._create_thumbnail(p["preview_img"], p["rotation"])

        self.draw_pages()

    def show_large_preview(self, index: int) -> None:
        p = self.pages_data[index]
        doc = fitz.open(self.pdf_path)
        page = doc.load_page(p["index"])
        pix = page.get_pixmap(matrix=fitz.Matrix(EDIT_RENDER_ZOOM, EDIT_RENDER_ZOOM))
        large_img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        doc.close()

        do_opt = self.main_app.api_settings.get("auto_optimize", True)
        opt_intensity = int(self.main_app.api_settings.get("opt_intensity", 60))
        is_baked = p.get("baked_enhanced", False)

        if p.get("session_enhanced") or (do_opt and not is_baked):
            large_img = enhance_document_image(large_img, intensity=opt_intensity)

        large_img = large_img.rotate(-p["rotation"], expand=True, fillcolor=(255, 255, 255))

        preview_win = tk.Toplevel(self)
        preview_win.title(f"Vorschau - {p['orig_name']}")

        screen_h = self.winfo_screenheight()
        target_h = int(screen_h * 0.9)
        aspect_ratio = large_img.width / large_img.height
        target_w = int(target_h * aspect_ratio)
        large_img.thumbnail((target_w, target_h), Image.LANCZOS)

        tk_large_img = ImageTk.PhotoImage(large_img)
        preview_win.geometry(f"{target_w}x{target_h}")
        apply_icon(preview_win)
        preview_win.transient(self)

        lbl = tk.Label(preview_win, image=tk_large_img, bg="white", cursor="hand2")
        lbl.image = tk_large_img  # Referenz halten, sonst GC
        lbl.pack(expand=True, fill="both")
        lbl.bind("<Button-1>", lambda e: preview_win.destroy())
        preview_win.bind("<Escape>", lambda e: preview_win.destroy())
        center_window_on_screen(preview_win)

    def draw_pages(self) -> None:
        for w in self.scroll_frame.winfo_children():
            w.destroy()

        btn_font = ("Segoe UI", 9, "bold")
        do_opt = self.main_app.api_settings.get("auto_optimize", True)

        for i, data in enumerate(self.pages_data):
            row = tk.Frame(self.scroll_frame, bg="white", bd=1, relief="solid")
            row.pack(fill="x", padx=10, pady=5)

            p_frame = tk.Frame(row, width=THUMB_W, height=THUMB_H + 5, bg="white")
            p_frame.pack_propagate(False)
            p_frame.pack(side="left")
            tk.Label(p_frame, image=data["img"], bg="white").pack(expand=True)

            i_frame = tk.Frame(row, width=120, bg="white")
            i_frame.pack_propagate(False)
            i_frame.pack(side="left", fill="y", padx=5)
            tk.Label(i_frame, text=f"Seite {i+1}", font=("Segoe UI", 14, "bold"), bg="white").pack(pady=(180, 0))
            tk.Label(i_frame, text=f"{data['orig_name'][:15]}...", font=("Segoe UI", 8), fg="gray", bg="white").pack()

            c_frame = tk.Frame(row, width=110, bg="white")
            c_frame.pack_propagate(False)
            c_frame.pack(side="right", fill="y", padx=5)

            tools_f = tk.Frame(c_frame, bg="white")
            tools_f.pack(expand=True, fill="x")

            tk.Button(tools_f, text="▲ Hoch", font=btn_font, bg="#6c757d", fg="white", bd=0, relief="flat", cursor="hand2", activebackground="#5a6268", activeforeground="white", command=lambda idx=i: self.move(idx, -1)).pack(fill="x", pady=2)
            tk.Button(tools_f, text="▼ Runter", font=btn_font, bg="#6c757d", fg="white", bd=0, relief="flat", cursor="hand2", activebackground="#5a6268", activeforeground="white", command=lambda idx=i: self.move(idx, 1)).pack(fill="x", pady=2)

            tk.Button(tools_f, text="🔎 Lupe", font=btn_font, bg="#17a2b8", fg="white", bd=0, relief="flat", cursor="hand2", activebackground="#138496", activeforeground="white", command=lambda idx=i: self.show_large_preview(idx)).pack(fill="x", pady=2)

            tk.Button(tools_f, text="🖌 Editor", font=btn_font, bg="#fd7e14", fg="white", bd=0, relief="flat", cursor="hand2", activebackground="#e86e10", activeforeground="white", command=lambda idx=i: self.open_mini_editor(idx)).pack(fill="x", pady=2)

            rot_f = tk.Frame(tools_f, bg="white")
            rot_f.pack(fill="x", pady=2)
            tk.Button(rot_f, text="↺ L", font=btn_font, bg="#6c757d", fg="white", bd=0, relief="flat", cursor="hand2", activebackground="#5a6268", activeforeground="white", command=lambda idx=i: self.rotate_page(idx, -90)).pack(side="left", fill="x", expand=True, padx=(0, 1))
            tk.Button(rot_f, text="R ↻", font=btn_font, bg="#6c757d", fg="white", bd=0, relief="flat", cursor="hand2", activebackground="#5a6268", activeforeground="white", command=lambda idx=i: self.rotate_page(idx, 90)).pack(side="left", fill="x", expand=True, padx=(1, 0))

            is_baked = data.get("baked_enhanced", False)
            if is_baked:
                btn_text, btn_color, active_c, btn_state, cmd = "✨ Optimiert", "#28a745", "#218838", tk.DISABLED, None
            elif do_opt:
                btn_text, btn_color, active_c, btn_state, cmd = "✨ Auto (An)", "#28a745", "#218838", tk.DISABLED, None
            else:
                btn_text = "↺ Reset" if data["session_enhanced"] else "✨ Auto"
                btn_color = "#28a745" if data["session_enhanced"] else "#6f42c1"
                active_c = "#218838" if data["session_enhanced"] else "#5a32a3"
                btn_state, cmd = tk.NORMAL, lambda idx=i: self.enhance_page(idx)

            tk.Button(
                tools_f, text=btn_text, font=btn_font, bg=btn_color, fg="white",
                bd=0, relief="flat",
                cursor="hand2" if btn_state == tk.NORMAL else "arrow",
                activebackground=active_c, activeforeground="white",
                state=btn_state, command=cmd,
            ).pack(fill="x", pady=2)

            tk.Button(tools_f, text="🗑 Löschen", font=btn_font, bg="#dc3545", fg="white", bd=0, relief="flat", cursor="hand2", activebackground="#c82333", activeforeground="white", command=lambda idx=i: self.mark_for_extraction(idx)).pack(fill="x", pady=(15, 2))

        self.scroll_frame.update_idletasks()
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def rotate_page(self, index: int, angle: int) -> None:
        p = self.pages_data[index]
        p["rotation"] = (p["rotation"] + angle) % 360
        p["img"] = self._create_thumbnail(p.get("preview_img", p["raw_img"]), p["rotation"])
        self.draw_pages()

    def move(self, index: int, direction: int) -> None:
        new = index + direction
        if 0 <= new < len(self.pages_data):
            self.pages_data[index], self.pages_data[new] = self.pages_data[new], self.pages_data[index]
            self.draw_pages()

    def mark_for_extraction(self, index: int) -> None:
        if len(self.pages_data) <= 1:
            InfoDialog(self, "Achtung", "Das Dokument muss mindestens eine Seite behalten.", True)
            return
        self.pending_extractions.append(self.pages_data.pop(index))
        self.draw_pages()

    def save_and_close(self) -> None:
        try:
            src = fitz.open(self.pdf_path)
            qual = int(self.main_app.api_settings.get("jpeg_quality", 75))

            for page in self.pending_extractions:
                ext_doc = fitz.open()
                orig_page = src.load_page(page["index"])

                if page.get("session_enhanced") and page.get("enhanced_img"):
                    new_page = ext_doc.new_page(width=orig_page.rect.width, height=orig_page.rect.height)
                    buffer = io.BytesIO()
                    page["enhanced_img"].save(buffer, format="JPEG", quality=qual, optimize=True)
                    new_page.insert_image(new_page.rect, stream=buffer.getvalue())
                else:
                    ext_doc.insert_pdf(src, from_page=page["index"], to_page=page["index"])

                ext_doc[0].set_rotation(ext_doc[0].rotation + page["rotation"])
                unique_id = uuid.uuid4().hex[:8]
                path = os.path.join(TEMP_DIR, f"Restored_{unique_id}.pdf")
                ext_doc.save(path, garbage=4, deflate=True)
                ext_doc.close()
                self.extract_callback(path, page["orig_name"])

            new_bundle = fitz.open()
            new_meta: list[str] = []
            new_enhanced_pages: dict[int, bool] = {}
            for new_idx, p in enumerate(self.pages_data):
                orig_page = src.load_page(p["index"])
                if p.get("session_enhanced") and p.get("enhanced_img"):
                    new_page = new_bundle.new_page(width=orig_page.rect.width, height=orig_page.rect.height)
                    buffer = io.BytesIO()
                    p["enhanced_img"].save(buffer, format="JPEG", quality=qual, optimize=True)
                    new_page.insert_image(new_page.rect, stream=buffer.getvalue())
                    new_page.set_rotation(new_page.rotation + p["rotation"])
                    new_enhanced_pages[new_idx] = True
                else:
                    new_bundle.insert_pdf(src, from_page=p["index"], to_page=p["index"])
                    new_bundle[-1].set_rotation(new_bundle[-1].rotation + p["rotation"])
                    if p.get("baked_enhanced"):
                        new_enhanced_pages[new_idx] = True

                new_meta.append(p["orig_name"])

            b = new_bundle.tobytes(garbage=4, deflate=True)
            new_bundle.close()
            src.close()
            with open(self.pdf_path, "wb") as f:
                f.write(b)
            self.parent_data["page_metadata"] = new_meta
            self.parent_data["enhanced_pages"] = new_enhanced_pages

            if len(self.pages_data) == 1:
                self.parent_data["suggested_name"] = sanitize_filename(self.pages_data[0]["orig_name"])
            self.callback()
            self.destroy()
        except Exception as e:
            logger.exception("Seiten-Editor: Speichern fehlgeschlagen")
            InfoDialog(self, "Fehler", str(e), True)
