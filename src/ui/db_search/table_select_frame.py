"""Table selection frame (Single Responsibility)."""

from __future__ import annotations

from typing import TYPE_CHECKING, List, Dict, Tuple, Any

import tkinter as tk
from tkinter import ttk

from ..theme import (
    COSMIC_BG, COSMIC_PANEL, COSMIC_SURFACE, COSMIC_TEXT,
    COSMIC_MUTED, COSMIC_BORDER, COSMIC_ACCENT,
)
from ..components.starfield import StarfieldMixin

if TYPE_CHECKING:
    from .app import DatabaseSearchApp


class TableSelectFrame(ttk.Frame, StarfieldMixin):
    def __init__(self, app: DatabaseSearchApp, parent: tk.Misc):
        super().__init__(parent, style="Cosmic.TFrame")
        self.app = app

        self.canvas = tk.Canvas(self, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        card_bg = COSMIC_SURFACE
        card_border = COSMIC_BORDER
        self.card = tk.Frame(
            self.canvas, bg=card_bg,
            highlightbackground=card_border, highlightthickness=1,
        )
        self.card_window = self.canvas.create_window(0, 0, window=self.card, anchor="center")

        container = tk.Frame(self.card, bg=card_bg, padx=24, pady=20)
        container.grid(row=0, column=0, sticky="nsew")

        tk.Label(
            container, text="Выбор таблицы", bg=card_bg, fg=COSMIC_TEXT,
            font=("Helvetica", 18, "bold"),
        ).pack(pady=(0, 12))

        self.listbox = tk.Listbox(
            container, height=12, width=50,
            bg=COSMIC_PANEL, fg=COSMIC_TEXT,
            selectbackground=COSMIC_ACCENT, selectforeground=COSMIC_TEXT,
            highlightbackground=COSMIC_BORDER, highlightcolor=COSMIC_BORDER,
            relief="flat",
        )
        self.listbox.pack(fill="both", expand=True)
        ttk.Button(
            container, text="Открыть", style="Cosmic.TButton", command=self._select
        ).pack(fill="x", pady=(10, 0))

        self.status_var = tk.StringVar(value="")
        tk.Label(container, textvariable=self.status_var, bg=card_bg, fg=COSMIC_MUTED).pack(
            pady=(10, 0)
        )

        self.init_starfield(self.canvas)

    # -- StarfieldMixin override -----------------------------------------------

    def on_starfield_resize(self, width: int, height: int) -> None:
        self._sf_canvas.coords(self.card_window, width / 2, height / 2)

    # -- Actions ---------------------------------------------------------------

    def set_tables(self, tables: List[str]) -> None:
        self.listbox.delete(0, tk.END)
        for table in tables:
            self.listbox.insert(tk.END, table)
        self.status_var.set(f"Найдено таблиц: {len(tables)}")

    def _select(self) -> None:
        selection = self.listbox.curselection()
        if not selection:
            self.app.notify("Выберите таблицу", level="warning")
            return
        table_name = self.listbox.get(selection[0])
        self.app.selected_table = table_name
        self.app.show_frame("search")
        self.app._frames["search"].load_table_metadata()

    def set_status(self, message: str) -> None:
        self.status_var.set(message)
