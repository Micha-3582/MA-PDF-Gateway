"""Mini-PDF-Editor (Stempel/Unterschrift/Text auf einer Seite platzieren).

Wird vom VisualReorderWindow geöffnet und schreibt geänderte Inhalte
(Texte, Bilder, Logos) per ``page.insert_text``/``insert_image`` dauerhaft
in das PDF zurück (``garbage=4, deflate=True``).
"""
from __future__ import annotations

import io
import os
import tkinter as tk
import uuid
from tkinter import colorchooser, filedialog, simpledialog
from typing import Any, Callable

import fitz
from PIL import Image, ImageTk

from .image_ops import enhance_document_image
from .logging_setup import logger
from .util import center_window_on_screen
from .widgets import InfoDialog, apply_icon


class MiniPDFEditor(tk.Toplevel):
    """Editor zum Aufbringen von Texten, Stempeln und Unterschriften auf
    eine einzelne PDF-Seite. ``callback`` wird nach erfolgreichem Speichern
    aufgerufen, damit der Aufrufer (Seiten-Editor) sein Thumbnail erneuern
    kann.
    """

    def __init__(
        self,
        parent: tk.Misc,
        pdf_path: str,
        page_index: int,
        callback: Callable[[], None],
        apply_opt: bool = False,
    ) -> None:
        super().__init__(parent)
        self.main_app = parent.main_app if hasattr(parent, "main_app") else parent
        self.title("PDF Workspace (Stempel & Unterschrift)")

        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        target_w = int(screen_w * 0.9)
        target_h = int(screen_h * 0.9)
        self.geometry(f"{target_w}x{target_h}")
        self.minsize(600, 600)

        apply_icon(self)
        self.transient(parent)
        self.grab_set()

        self.pdf_path = pdf_path
        self.page_index = page_index
        self.callback = callback
        self.apply_opt = apply_opt

        self.elements: list[dict[str, Any]] = []
        self.selected_idx: int | None = None
        self.current_color = "#000000"
        self.zoom = 1.0
        self.fit_factor = 1.0
        self.drag_data = {"x": 0, "y": 0, "item": None}

        self.is_bold = tk.BooleanVar(value=False)
        self.is_italic = tk.BooleanVar(value=False)
        self.is_underline = tk.BooleanVar(value=False)

        toolbar = tk.Frame(self, bg="#343a40", pady=10, padx=10)
        toolbar.pack(fill="x")
        btn_font = ("Segoe UI", 9, "bold")

        tk.Button(toolbar, text="+ Text", bg="#17a2b8", fg="white", font=btn_font, bd=0, relief="flat", cursor="hand2", padx=10, command=self.add_text).pack(side="left", padx=5)
        tk.Button(toolbar, text="+ Bild / Logo", bg="#17a2b8", fg="white", font=btn_font, bd=0, relief="flat", cursor="hand2", padx=10, command=self.add_image).pack(side="left", padx=5)

        self.btn_color = tk.Button(toolbar, text="■ Farbe", fg=self.current_color, bg="#f8f9fa", font=btn_font, bd=0, relief="flat", cursor="hand2", padx=5, command=self.choose_color)
        self.btn_color.pack(side="left", padx=5)

        style_f = tk.Frame(toolbar, bg="#343a40")
        style_f.pack(side="left", padx=(5, 10))
        tk.Checkbutton(style_f, text="B", font=("Segoe UI", 9, "bold"), bg="#e2e6ea", indicatoron=False, variable=self.is_bold, command=self.update_style).pack(side="left", padx=1)
        tk.Checkbutton(style_f, text="I", font=("Segoe UI", 9, "italic"), bg="#e2e6ea", indicatoron=False, variable=self.is_italic, command=self.update_style).pack(side="left", padx=1)
        tk.Checkbutton(style_f, text="U", font=("Segoe UI", 9, "underline"), bg="#e2e6ea", indicatoron=False, variable=self.is_underline, command=self.update_style).pack(side="left", padx=1)

        tk.Label(toolbar, text="Skalierung:", bg="#343a40", fg="white", font=("Segoe UI", 9)).pack(side="left", padx=(10, 2))
        self.scale_var = tk.DoubleVar()
        self.slider = tk.Scale(toolbar, variable=self.scale_var, from_=8, to=150, orient=tk.HORIZONTAL, bg="#343a40", fg="white", bd=0, highlightthickness=0, showvalue=False, length=100, command=self.on_slider_change)
        self.slider.pack(side="left", padx=2)

        tk.Button(toolbar, text="🗑 Löschen", bg="#dc3545", fg="white", font=btn_font, bd=0, relief="flat", cursor="hand2", padx=10, command=self.delete_selected).pack(side="left", padx=15)

        tk.Button(toolbar, text="💾 In PDF brennen", bg="#28a745", fg="white", font=btn_font, bd=0, relief="flat", cursor="hand2", padx=15, command=self.save_pdf).pack(side="right", padx=5)
        tk.Button(toolbar, text="🚪 Schließen", bg="#6c757d", fg="white", font=btn_font, bd=0, relief="flat", cursor="hand2", padx=10, command=self.destroy).pack(side="right", padx=5)

        self.canvas_frame = tk.Frame(self, bg="#e2e6ea")
        self.canvas_frame.pack(fill="both", expand=True)
        self.canvas_frame.rowconfigure(0, weight=1)
        self.canvas_frame.columnconfigure(0, weight=1)

        self.canvas = tk.Canvas(self.canvas_frame, bg="#e2e6ea", highlightthickness=0)
        vbar = tk.Scrollbar(self.canvas_frame, orient="vertical", command=self.canvas.yview)
        hbar = tk.Scrollbar(self.canvas_frame, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=vbar.set, xscrollcommand=hbar.set)

        self.canvas.grid(row=0, column=0, sticky="nsew")
        vbar.grid(row=0, column=1, sticky="ns")
        hbar.grid(row=1, column=0, sticky="ew")

        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_motion)
        self.canvas.bind("<MouseWheel>", self.on_mousewheel)
        self.canvas.bind("<Control-MouseWheel>", self.on_zoom)
        self.bind("<Configure>", self.on_resize)
        # Tastatur-Shortcuts im Editor: Esc=Schließen, Entf=Element löschen
        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Delete>", lambda _e: self.delete_selected())

        info_text = "Scrollen: Mausrad | Zoomen: STRG + Mausrad | Klicke Elemente an, um sie mit dem Regler zu skalieren oder zu verschieben."
        tk.Label(self, text=info_text, bg="#f8f9fa", fg="#6c757d", font=("Segoe UI", 9, "italic"), pady=5).pack(fill="x", side="bottom")

        doc = fitz.open(self.pdf_path)
        self.orig_a4_page = doc[self.page_index]
        self.page_w, self.page_h = self.orig_a4_page.rect.width, self.orig_a4_page.rect.height
        doc.close()

        self.render_workspace()
        center_window_on_screen(self)

    # ------------------------------------------------------------------ Zoom / Resize
    def get_effective_scale(self) -> float:
        return self.zoom * self.fit_factor

    def on_mousewheel(self, event: tk.Event) -> None:
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def on_zoom(self, event: tk.Event) -> None:
        if event.delta > 0:
            self.zoom = min(4.0, self.zoom * 1.1)
        else:
            self.zoom = max(0.2, self.zoom / 1.1)
        self.render_workspace()

    def on_resize(self, event: tk.Event | None = None) -> None:
        if not hasattr(self, "orig_a4_page"):
            return
        if getattr(self, "drag_data", {}).get("item"):
            return

        if event and event.widget == self:
            if hasattr(self, "_last_w") and self._last_w == event.width and self._last_h == event.height:
                return
            self._last_w = event.width
            self._last_h = event.height
        else:
            return

        if hasattr(self, "_resize_timer") and self._resize_timer:
            self.after_cancel(self._resize_timer)
        self._resize_timer = self.after(150, self.do_resize_render)

    def do_resize_render(self) -> None:
        ch = self.canvas.winfo_height()
        cw = self.canvas.winfo_width()
        if ch > 100 and cw > 100:
            fit_y = (ch - 20) / self.page_h
            fit_x = (cw - 20) / self.page_w
            self.fit_factor = min(fit_x, fit_y)
        self.render_workspace()

    # ------------------------------------------------------------------ Rendering
    def get_tk_font(self, el: dict[str, Any], effective_scale: float) -> tuple:
        styles = []
        if el.get("bold"):
            styles.append("bold")
        if el.get("italic"):
            styles.append("italic")
        if el.get("underline"):
            styles.append("underline")
        c_size = max(1, int(el["pdf_size"] * effective_scale))
        return ("Arial", -c_size, " ".join(styles))

    def render_workspace(self) -> None:
        self.canvas.delete("all")
        doc = fitz.open(self.pdf_path)
        page = doc[self.page_index]

        scale = self.get_effective_scale()

        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale))
        bg_img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        doc.close()

        if self.apply_opt:
            opt_intensity = int(self.main_app.api_settings.get("opt_intensity", 60))
            bg_img = enhance_document_image(bg_img, intensity=opt_intensity)

        self.bg_image = bg_img
        self.tk_bg = ImageTk.PhotoImage(self.bg_image)

        self.canvas.create_image(10, 10, image=self.tk_bg, anchor=tk.NW, tags="bg")
        self.canvas.config(scrollregion=(0, 0, pix.width + 20, pix.height + 20))
        self.canvas.tag_lower("bg")

        for idx, el in enumerate(self.elements):
            cx = el["pdf_x"] * scale + 10
            cy = el["pdf_y"] * scale + 10

            if el["type"] == "text":
                item_id = self.canvas.create_text(
                    cx, cy, text=el["text"], font=self.get_tk_font(el, scale),
                    fill=el["color"], anchor=tk.SW, tags=("draggable", f"el_{idx}"),
                )
                el["canvas_id"] = item_id
            elif el["type"] == "image":
                c_scale = el["pdf_scale"] * scale
                new_w = max(5, int(el["orig_img"].width * c_scale))
                new_h = max(5, int(el["orig_img"].height * c_scale))
                resized = el["orig_img"].resize((new_w, new_h), Image.LANCZOS)
                el["tk_img"] = ImageTk.PhotoImage(resized)
                item_id = self.canvas.create_image(
                    cx, cy, image=el["tk_img"], anchor=tk.NW,
                    tags=("draggable", f"el_{idx}"),
                )
                el["canvas_id"] = item_id

        self.draw_selection_box()

    def draw_selection_box(self) -> None:
        self.canvas.delete("sel_box")
        if self.selected_idx is not None and self.selected_idx < len(self.elements):
            el = self.elements[self.selected_idx]
            if not el.get("canvas_id"):
                return
            bbox = self.canvas.bbox(el["canvas_id"])
            if bbox:
                self.canvas.create_rectangle(
                    bbox[0] - 2, bbox[1] - 2, bbox[2] + 2, bbox[3] + 2,
                    outline="#0078d7", width=2, dash=(4, 4), tags="sel_box",
                )
                self.canvas.tag_raise("sel_box")

    # ------------------------------------------------------------------ Selection / Editing
    def select_item(self, idx: int | None) -> None:
        self.selected_idx = idx
        self.draw_selection_box()
        if idx is None:
            return
        el = self.elements[idx]
        if el["type"] == "text":
            self.slider.config(from_=8, to=150)
            self.scale_var.set(el["pdf_size"])
            self.current_color = el["color"]
            self.btn_color.config(fg=self.current_color)
            self.is_bold.set(el.get("bold", False))
            self.is_italic.set(el.get("italic", False))
            self.is_underline.set(el.get("underline", False))
        elif el["type"] == "image":
            self.slider.config(from_=5, to=300)
            self.scale_var.set(el["pdf_scale"] * 100)
            self.is_bold.set(False)
            self.is_italic.set(False)
            self.is_underline.set(False)

    def choose_color(self) -> None:
        color_code = colorchooser.askcolor(title="Farbe wählen", initialcolor=self.current_color)[1]
        if not color_code:
            return
        self.current_color = color_code
        self.btn_color.config(fg=self.current_color)
        if self.selected_idx is not None and self.elements[self.selected_idx]["type"] == "text":
            el = self.elements[self.selected_idx]
            el["color"] = self.current_color
            self.canvas.itemconfig(el["canvas_id"], fill=self.current_color)

    def update_style(self) -> None:
        if self.selected_idx is None:
            return
        el = self.elements[self.selected_idx]
        if el["type"] != "text":
            return
        el["bold"] = self.is_bold.get()
        el["italic"] = self.is_italic.get()
        el["underline"] = self.is_underline.get()
        scale = self.get_effective_scale()
        self.canvas.itemconfig(el["canvas_id"], font=self.get_tk_font(el, scale))
        self.draw_selection_box()

    def on_slider_change(self, val: str) -> None:
        if self.selected_idx is None:
            return
        v = float(val)
        el = self.elements[self.selected_idx]
        scale = self.get_effective_scale()

        if el["type"] == "text":
            el["pdf_size"] = v
            self.canvas.itemconfig(el["canvas_id"], font=self.get_tk_font(el, scale))
        elif el["type"] == "image":
            el["pdf_scale"] = v / 100.0
            c_scale = el["pdf_scale"] * scale
            new_w = max(5, int(el["orig_img"].width * c_scale))
            new_h = max(5, int(el["orig_img"].height * c_scale))
            resized = el["orig_img"].resize((new_w, new_h), Image.LANCZOS)
            el["tk_img"] = ImageTk.PhotoImage(resized)
            self.canvas.itemconfig(el["canvas_id"], image=el["tk_img"])
        self.draw_selection_box()

    def delete_selected(self) -> None:
        if self.selected_idx is None:
            return
        self.canvas.delete(self.elements[self.selected_idx]["canvas_id"])
        self.elements.pop(self.selected_idx)
        self.selected_idx = None
        self.canvas.delete("sel_box")

    def add_text(self) -> None:
        txt = simpledialog.askstring("Text", "Dein Text:", parent=self)
        if not txt:
            return
        cx = self.canvas.canvasx(self.canvas.winfo_width() / 2)
        cy = self.canvas.canvasy(self.canvas.winfo_height() / 2)

        scale = self.get_effective_scale()
        pdf_x = (cx - 10) / scale
        pdf_y = (cy - 10) / scale

        self.elements.append({
            "type": "text", "text": txt, "pdf_x": pdf_x, "pdf_y": pdf_y,
            "pdf_size": 24, "color": self.current_color,
            "bold": self.is_bold.get(), "italic": self.is_italic.get(),
            "underline": self.is_underline.get(),
        })
        self.render_workspace()
        self.select_item(len(self.elements) - 1)

    def add_image(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("Bilder", "*.png;*.jpg;*.jpeg")], parent=self)
        if not path:
            return
        try:
            img = Image.open(path)
            base_scale = 150.0 / img.width
            cx = self.canvas.canvasx(self.canvas.winfo_width() / 2)
            cy = self.canvas.canvasy(self.canvas.winfo_height() / 2)
            scale = self.get_effective_scale()
            pdf_x = (cx - 10) / scale
            pdf_y = (cy - 10) / scale

            self.elements.append({
                "type": "image", "path": path, "orig_img": img,
                "pdf_x": pdf_x, "pdf_y": pdf_y, "pdf_scale": base_scale,
            })
            self.render_workspace()
            self.select_item(len(self.elements) - 1)
        except Exception:
            logger.exception("Bild konnte nicht geladen werden: %s", path)
            InfoDialog(self, "Fehler", "Das Bild konnte nicht geladen werden.", True)

    # ------------------------------------------------------------------ Drag-Handling
    def on_press(self, event: tk.Event) -> None:
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)

        valid_overlapping = []
        for i in self.canvas.find_overlapping(cx - 5, cy - 5, cx + 5, cy + 5):
            if "draggable" in self.canvas.gettags(i):
                valid_overlapping.append(i)

        if valid_overlapping:
            item = valid_overlapping[-1]
            for idx, el in enumerate(self.elements):
                if el.get("canvas_id") == item:
                    self.select_item(idx)
                    self.drag_data["item"] = item
                    self.drag_data["x"] = cx
                    self.drag_data["y"] = cy
                    break
        else:
            self.select_item(None)
            self.drag_data["item"] = None

    def on_motion(self, event: tk.Event) -> None:
        if self.drag_data["item"] and self.selected_idx is not None:
            cx = self.canvas.canvasx(event.x)
            cy = self.canvas.canvasy(event.y)
            dx = cx - self.drag_data["x"]
            dy = cy - self.drag_data["y"]

            self.canvas.move(self.drag_data["item"], dx, dy)
            self.canvas.move("sel_box", dx, dy)

            scale = self.get_effective_scale()
            self.elements[self.selected_idx]["pdf_x"] += dx / scale
            self.elements[self.selected_idx]["pdf_y"] += dy / scale

            self.drag_data["x"] = cx
            self.drag_data["y"] = cy

    # ------------------------------------------------------------------ Persistieren
    def save_pdf(self) -> None:
        self.canvas.delete("sel_box")
        apply_dialog = InfoDialog(self, "PDF brennen...", "Bitte warten...", False, show_ok=False)
        apply_dialog.update()

        doc = fitz.open(self.pdf_path)
        page = doc[self.page_index]

        def hex_to_rgb(hex_color: str) -> tuple[float, float, float]:
            hex_color = hex_color.lstrip("#")
            return tuple(int(hex_color[i:i + 2], 16) / 255.0 for i in (0, 2, 4))  # type: ignore[return-value]

        for el in self.elements:
            if el["type"] == "text":
                fname = "helv"
                if el.get("bold") and el.get("italic"):
                    fname = "heob"
                elif el.get("bold"):
                    fname = "hebo"
                elif el.get("italic"):
                    fname = "heit"

                rgb = hex_to_rgb(el["color"])
                y_baseline = el["pdf_y"] - (el["pdf_size"] * 0.22)

                page.insert_text(
                    fitz.Point(el["pdf_x"], y_baseline), el["text"],
                    fontsize=el["pdf_size"], color=rgb, fontname=fname, overlay=True,
                )

                if el.get("underline"):
                    tw = fitz.get_text_length(el["text"], fontname=fname, fontsize=el["pdf_size"])
                    p1 = fitz.Point(el["pdf_x"], y_baseline + el["pdf_size"] * 0.1)
                    p2 = fitz.Point(el["pdf_x"] + tw, y_baseline + el["pdf_size"] * 0.1)
                    page.draw_line(p1, p2, color=rgb, width=el["pdf_size"] * 0.08, overlay=True)

            elif el["type"] == "image":
                pdf_w = el["orig_img"].width * el["pdf_scale"]
                pdf_h = el["orig_img"].height * el["pdf_scale"]
                rect = fitz.Rect(el["pdf_x"], el["pdf_y"], el["pdf_x"] + pdf_w, el["pdf_y"] + pdf_h)

                buffer = io.BytesIO()
                el["orig_img"].save(buffer, format="PNG")
                page.insert_image(rect, stream=buffer.getvalue(), overlay=True)

        temp_path = self.pdf_path + f".{uuid.uuid4().hex[:8]}.tmp"
        doc.save(temp_path, garbage=4, deflate=True)
        doc.close()

        os.replace(temp_path, self.pdf_path)

        self.elements = []
        self.selected_idx = None
        apply_dialog.destroy()

        self.callback()
        self.render_workspace()
