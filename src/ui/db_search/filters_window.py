"""Filters modal window (Single Responsibility)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Dict, Tuple

import tkinter as tk
from tkinter import ttk

from ..theme import (
    COSMIC_BG, COSMIC_PANEL, COSMIC_SURFACE, COSMIC_TEXT,
    COSMIC_MUTED, COSMIC_BORDER, COSMIC_ACCENT,
)

if TYPE_CHECKING:
    from .search_frame import SearchFrame


class FiltersWindow:
    """Modal window for configuring search filters."""

    def __init__(self, owner: SearchFrame):
        self.owner = owner
        self.top = tk.Toplevel(owner)
        self.top.title("Фильтры")
        self.top.geometry("760x640")
        self.top.transient(owner.winfo_toplevel())
        self.top.grab_set()
        self.top.configure(bg=COSMIC_BG)

        self.widgets: Dict[str, Tuple[str, tk.Widget]] = {}

        container = ttk.Frame(self.top, padding=16, style="Cosmic.Modal.TFrame")
        container.pack(fill="both", expand=True)

        header = ttk.Frame(container, style="Cosmic.Modal.TFrame")
        header.pack(fill="x", pady=(0, 12))
        ttk.Label(header, text="Фильтры", style="Cosmic.Modal.Header.TLabel").pack(anchor="w")
        ttk.Label(
            header, text="Выберите нужные параметры для поиска",
            style="Cosmic.Modal.Subtitle.TLabel",
        ).pack(anchor="w", pady=(4, 0))

        card = tk.Frame(
            container, bg=COSMIC_SURFACE,
            highlightbackground=COSMIC_BORDER, highlightthickness=1,
        )
        card.pack(fill="both", expand=True, pady=(0, 12))

        canvas = tk.Canvas(card, highlightthickness=0, bg=COSMIC_SURFACE)
        scrollbar = ttk.Scrollbar(
            card, orient="vertical", command=canvas.yview,
            style="Cosmic.Vertical.TScrollbar",
        )
        self.scrollable = tk.Frame(canvas, bg=COSMIC_SURFACE)
        self.scrollable.bind(
            "<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        self._scrollable_window = canvas.create_window(
            (0, 0), window=self.scrollable, anchor="nw"
        )
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        canvas.bind(
            "<Configure>",
            lambda e: canvas.itemconfigure(self._scrollable_window, width=e.width),
        )

        action_bar = ttk.Frame(container, padding=10, style="Cosmic.Toolbar.TFrame")
        action_bar.pack(fill="x")
        ttk.Button(
            action_bar, text="Применить", style="Cosmic.TButton", command=self._apply
        ).pack(side="left", fill="x", expand=True, padx=(0, 6))
        ttk.Button(
            action_bar, text="Отмена", command=self._cancel, style="TButton"
        ).pack(side="left", fill="x", expand=True, padx=(6, 0))

        self._build_widgets()

    # -- Widget construction ---------------------------------------------------

    def _build_widgets(self) -> None:
        table_name = self.owner.app.selected_table
        if not table_name:
            return
        is_obimp = table_name.lower() == "obimp_msgslog"

        for col in self.owner.app.table_columns:
            col_name = col["name"]
            block = tk.Frame(
                self.scrollable, bg=COSMIC_PANEL,
                highlightbackground=COSMIC_BORDER, highlightthickness=1,
            )
            block.pack(fill="x", expand=True, padx=12, pady=(0, 12))

            tk.Label(
                block, text=col_name, bg=COSMIC_PANEL, fg=COSMIC_TEXT,
                font=("Helvetica", 11, "bold"), anchor="w",
            ).pack(anchor="w", padx=12, pady=(10, 6))

            if is_obimp and col_name in ("msg_text", "msg_dt"):
                hint = (
                    "Год (2024), месяц (2024-12) или дата (2024-12-10)"
                    if col_name == "msg_dt"
                    else f"Введите значение для {col_name}"
                )
                entry = ttk.Entry(block, style="Cosmic.TEntry")
                entry.pack(fill="x", expand=True, padx=12)
                tk.Label(block, text=hint, bg=COSMIC_PANEL, fg=COSMIC_MUTED, anchor="w").pack(
                    anchor="w", padx=12, pady=(6, 10)
                )
                self.widgets[col_name] = ("entry", entry)
            else:
                listbox = tk.Listbox(
                    block, height=8, selectmode="extended",
                    bg=COSMIC_SURFACE, fg=COSMIC_TEXT,
                    selectbackground=COSMIC_ACCENT, selectforeground=COSMIC_TEXT,
                    highlightbackground=COSMIC_BORDER, highlightcolor=COSMIC_BORDER,
                    relief="flat",
                )
                listbox.insert(tk.END, "Загрузка...")
                listbox.configure(state="disabled")
                listbox.pack(fill="x", expand=True, padx=12, pady=(0, 10))
                self.widgets[col_name] = ("listbox", listbox)
                self.owner.load_filter_values(table_name, col_name, listbox)

        self.owner.apply_saved_filters_to_widgets(self.widgets)

    # -- Actions ---------------------------------------------------------------

    def _apply(self) -> None:
        self.owner.apply_filters_from_window(self)
        self.top.destroy()

    def _cancel(self) -> None:
        self.top.destroy()
