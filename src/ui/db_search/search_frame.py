"""Search frame — main search UI with chat view (Single Responsibility)."""

from __future__ import annotations

import re
import time
import threading
import textwrap
from pathlib import Path
from datetime import datetime
from typing import TYPE_CHECKING, Optional, List, Dict, Tuple, Any

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk, messagebox, filedialog

try:
    from openpyxl import Workbook

    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False

from ..theme import (
    COSMIC_BG, COSMIC_PANEL, COSMIC_SURFACE, COSMIC_TEXT,
    COSMIC_MUTED, COSMIC_BORDER, COSMIC_ACCENT, COSMIC_ACCENT_DARK,
)
from ..components.starfield import StarfieldMixin
from .filters_window import FiltersWindow
from ...config.constants import DEFAULT_PAGE_SIZE, OBIMP_TABLE_NAME

if TYPE_CHECKING:
    from .app import DatabaseSearchApp


class SearchFrame(ttk.Frame, StarfieldMixin):
    def __init__(self, app: DatabaseSearchApp, parent: tk.Misc):
        super().__init__(parent, style="Cosmic.TFrame")
        self.app = app

        self.current_page = 0
        self.page_size = DEFAULT_PAGE_SIZE
        self.total_count = 0
        self.filter_value_mapping: Dict[str, Dict[str, str]] = {}
        self.current_search_filters: Dict[str, List[str]] = {}
        self.current_conversation_key: Optional[str] = None
        self.conversation_index_to_key: Dict[int, str] = {}
        self.applied_filters: Dict[str, List[str]] = {}
        self.pending_filter_selections: Dict[str, List[str]] = {}
        self.conversation_count_cache: Dict[str, int] = {}
        self.current_results: List[Tuple] = []
        self.current_raw_results: List[Tuple] = []

        self._build_layout()

    # -- Layout ----------------------------------------------------------------

    def _build_layout(self) -> None:
        self.bg_canvas = tk.Canvas(self, highlightthickness=0)
        self.bg_canvas.place(relx=0, rely=0, relwidth=1, relheight=1)

        self.init_starfield(
            self.bg_canvas,
            star_density=10000, min_stars=120, max_stars=220,
            speed_range=(0.1, 0.4), drift_range=(-0.1, 0.1),
            radius_range=(0.6, 1.4), animate_interval=60,
        )

        self.content_frame = ttk.Frame(self, style="Cosmic.TFrame")
        self.content_frame.place(relx=0, rely=0, relwidth=1, relheight=1)

        # Toolbar
        self.toolbar = ttk.Frame(self.content_frame, padding=(10, 8), style="Cosmic.Toolbar.TFrame")
        self.toolbar.pack(fill="x")
        self.toolbar.columnconfigure(0, weight=1)
        self.toolbar.columnconfigure(1, weight=0)

        pagination = ttk.Frame(self.toolbar, padding=0, style="Cosmic.Toolbar.TFrame")
        pagination.grid(row=0, column=0, sticky="w")

        self.first_button = ttk.Button(pagination, text="<<", command=self.on_first, style="Cosmic.TButton")
        self.prev_button = ttk.Button(pagination, text="Назад", command=self.on_prev, style="Cosmic.TButton")
        self.goto_button = ttk.Button(pagination, text="Перейти", command=self.on_goto, style="Cosmic.TButton")
        self.next_button = ttk.Button(pagination, text="Вперед", command=self.on_next, style="Cosmic.TButton")
        self.last_button = ttk.Button(pagination, text=">>", command=self.on_last, style="Cosmic.TButton")
        self.page_label_var = tk.StringVar(value="Страница 1")
        page_label = ttk.Label(pagination, textvariable=self.page_label_var, style="Cosmic.Muted.TLabel")

        self.first_button.pack(side="left", padx=4)
        self.prev_button.pack(side="left", padx=4)
        self.goto_button.pack(side="left", padx=4)
        page_label.pack(side="left", padx=10)
        self.next_button.pack(side="left", padx=4)
        self.last_button.pack(side="left", padx=4)

        buttons_frame = ttk.Frame(self.toolbar, style="Cosmic.Toolbar.TFrame")
        buttons_frame.grid(row=0, column=1, sticky="e")

        self.title_var = tk.StringVar(value="")
        self.search_button = ttk.Button(buttons_frame, text="Поиск", command=self.on_search, style="Cosmic.TButton")
        self.filters_button = ttk.Button(buttons_frame, text="Фильтры", command=self.on_filters, style="TButton")
        self.fetch_button = ttk.Button(buttons_frame, text="Загрузить AD", command=self.on_fetch, style="Cosmic.TButton")
        self.reload_button = ttk.Button(buttons_frame, text="Перезагрузить БД", command=self.on_reload_db, style="TButton")
        self.export_button = ttk.Button(buttons_frame, text="Экспорт в Excel", command=self.on_export, style="TButton")
        self.back_button = ttk.Button(buttons_frame, text="Назад к таблицам", command=self.on_back, style="TButton")
        self.clear_filters_button = ttk.Button(buttons_frame, text="Очистить фильтры", command=self.on_clear_filters, style="TButton")

        for idx, btn in enumerate([
            self.search_button, self.filters_button, self.fetch_button,
            self.reload_button, self.export_button, self.back_button,
            self.clear_filters_button,
        ]):
            buttons_frame.columnconfigure(idx, weight=1, uniform="toolbar")
            btn.grid(row=0, column=idx, sticky="ew", padx=3)

        # Split panes
        self.split = ttk.Panedwindow(self.content_frame, orient="horizontal", style="Cosmic.TPanedwindow")
        self.split.pack(fill="both", expand=True)
        try:
            self.split.configure(sashwidth=8, sashrelief="flat")
        except tk.TclError:
            pass

        left_panel = ttk.Frame(self.split, padding=6, style="Cosmic.TFrame")
        right_panel = ttk.Frame(self.split, padding=6, style="Cosmic.TFrame")
        self.split.add(left_panel, weight=2)
        self.split.add(right_panel, weight=1)

        # Conversation list
        ttk.Label(left_panel, text="Переписки", style="Cosmic.Section.TLabel").pack(anchor="w")
        conv_frame = ttk.Frame(left_panel, style="Cosmic.TFrame")
        conv_frame.pack(fill="both", expand=True)
        self.conversation_canvas = tk.Canvas(conv_frame, highlightthickness=0, bg=COSMIC_BG)
        conv_scroll = ttk.Scrollbar(
            conv_frame, orient="vertical", command=self.conversation_canvas.yview,
            style="Cosmic.Vertical.TScrollbar",
        )
        self.conversation_canvas.configure(yscrollcommand=conv_scroll.set)
        self.conversation_canvas.pack(side="left", fill="both", expand=True)
        conv_scroll.pack(side="right", fill="y")

        self.conversation_list_frame = ttk.Frame(self.conversation_canvas, style="Cosmic.TFrame")
        self.conversation_window = self.conversation_canvas.create_window(
            (0, 0), window=self.conversation_list_frame, anchor="nw"
        )
        self.conversation_list_frame.bind(
            "<Configure>",
            lambda _: self.conversation_canvas.configure(scrollregion=self.conversation_canvas.bbox("all")),
        )
        self.conversation_canvas.bind("<Configure>", self._on_conversation_canvas_configure)
        self.conversation_canvas.bind("<Enter>", self._bind_conversation_mousewheel)
        self.conversation_canvas.bind("<Leave>", self._unbind_conversation_mousewheel)

        self._conversation_cards: Dict[str, Dict[str, Any]] = {}
        self._conversation_previews: List[Tuple[tk.Label, str]] = []
        self._conversation_selected_key: Optional[str] = None
        self._preview_font = tkfont.Font(family="Helvetica", size=11)
        self._preview_wrap_px = 360

        # Messages area
        self.loading_frame = ttk.Frame(right_panel, style="Cosmic.Panel.TFrame")
        self.loading_label = ttk.Label(self.loading_frame, text="Загрузка...", style="Cosmic.Panel.TLabel")
        self.loading_label.pack(pady=(20, 8))
        self.loading_spinner = ttk.Progressbar(
            self.loading_frame, mode="indeterminate", length=160,
            style="Cosmic.Horizontal.TProgressbar",
        )
        self.loading_spinner.pack()

        msg_frame = ttk.Frame(right_panel, style="Cosmic.Panel.TFrame")
        msg_frame.pack(fill="both", expand=True)
        self.messages_text = tk.Text(
            msg_frame, wrap="word", state="disabled",
            bg=COSMIC_PANEL, fg=COSMIC_TEXT, insertbackground=COSMIC_TEXT,
            relief="flat", highlightbackground=COSMIC_BORDER, highlightcolor=COSMIC_BORDER,
            font=("Helvetica", 11), padx=12, pady=12,
        )
        msg_scroll = ttk.Scrollbar(
            msg_frame, orient="vertical", command=self.messages_text.yview,
            style="Cosmic.Vertical.TScrollbar",
        )
        self.messages_text.configure(yscrollcommand=msg_scroll.set)
        self.messages_text.pack(side="left", fill="both", expand=True)
        msg_scroll.pack(side="right", fill="y")

        self.messages_text.tag_configure("incoming", background="#1f2937", lmargin1=12, lmargin2=12, rmargin=140, spacing1=4, spacing2=2, spacing3=8)
        self.messages_text.tag_configure("outgoing", background="#1e3a8a", lmargin1=140, lmargin2=140, rmargin=12, justify="right", spacing1=4, spacing2=2, spacing3=8)
        self.messages_text.tag_configure("meta", foreground=COSMIC_MUTED, font=("Helvetica", 9))
        self.messages_text.tag_configure("header", foreground=COSMIC_TEXT, font=("Helvetica", 10, "bold"))
        self.messages_text.tag_configure("gap", background=COSMIC_PANEL, spacing1=4, spacing3=6)
        self.messages_text.tag_configure("date_separator", foreground="#93c5fd", background=COSMIC_SURFACE, font=("Helvetica", 10, "bold"), justify="center", spacing1=8, spacing3=8)

        self.status_var = tk.StringVar(value="")
        ttk.Label(self.content_frame, textvariable=self.status_var, anchor="w", style="Cosmic.Muted.TLabel").pack(side="bottom", fill="x")

    # -- Public API ------------------------------------------------------------

    def set_status(self, message: str) -> None:
        self.status_var.set(message)

    def load_table_metadata(self) -> None:
        table_name = self.app.selected_table
        if not table_name:
            return
        self.title_var.set("")
        self.current_page = 0
        self.total_count = 0
        self.current_conversation_key = None
        self.conversation_index_to_key = {}
        self.applied_filters = {}
        self.pending_filter_selections = {}
        self.filter_value_mapping = {}
        self.conversation_count_cache = {}

        is_obimp = table_name.lower() == OBIMP_TABLE_NAME
        self.fetch_button.configure(state="normal" if is_obimp else "disabled")

        if not self.app.db_manager:
            return
        columns = self.app.db_manager.get_table_columns(table_name)
        self.app.table_columns = columns
        self.perform_search({})

    def show_loading(self, message: str = "Загрузка...") -> None:
        self.loading_label.configure(text=message)
        self.loading_frame.pack(fill="both", expand=True)
        self.messages_text.pack_forget()
        self.loading_spinner.start(10)

    def hide_loading(self) -> None:
        self.loading_spinner.stop()
        self.loading_frame.pack_forget()
        self.messages_text.pack(fill="both", expand=True)

    # -- Toolbar actions -------------------------------------------------------

    def on_search(self) -> None:
        self.current_page = 0
        self.perform_search(self.applied_filters)

    def on_filters(self) -> None:
        FiltersWindow(self)

    def on_first(self) -> None:
        if self.current_page > 0:
            self.current_page = 0
            self.perform_search(self.applied_filters)

    def on_prev(self) -> None:
        if self.current_page > 0:
            self.current_page -= 1
            self.perform_search(self.applied_filters)

    def on_goto(self) -> None:
        top = tk.Toplevel(self)
        top.title("Перейти на страницу")
        top.geometry("300x150")
        top.transient(self.winfo_toplevel())
        top.grab_set()
        top.configure(bg=COSMIC_BG)
        container = ttk.Frame(top, padding=16, style="Cosmic.Modal.TFrame")
        container.pack(fill="both", expand=True)
        ttk.Label(container, text="Номер страницы:", style="Cosmic.Modal.Subtitle.TLabel").pack(anchor="w", pady=(0, 6))
        page_var = tk.StringVar()
        entry = ttk.Entry(container, textvariable=page_var, style="Cosmic.TEntry")
        entry.pack(fill="x")
        entry.focus()

        def submit():
            try:
                pn = int(page_var.get())
                tp = max(1, (self.total_count + self.page_size - 1) // self.page_size)
                if pn < 1 or pn > tp:
                    self.app.notify(f"Страница должна быть от 1 до {tp}", level="error")
                    return
                self.current_page = pn - 1
                self.perform_search(self.applied_filters)
                top.destroy()
            except ValueError:
                self.app.notify("Введите корректный номер", level="error")

        ttk.Button(container, text="Перейти", style="Accent.TButton", command=submit).pack(pady=(12, 0))

    def on_next(self) -> None:
        tp = max(1, (self.total_count + self.page_size - 1) // self.page_size)
        if self.current_page + 1 < tp:
            self.current_page += 1
            self.perform_search(self.applied_filters)

    def on_last(self) -> None:
        tp = max(1, (self.total_count + self.page_size - 1) // self.page_size)
        if tp > 0:
            self.current_page = tp - 1
            self.perform_search(self.applied_filters)

    def on_fetch(self) -> None:
        self._show_ad_credentials_dialog()

    def on_reload_db(self) -> None:
        db_path = self.app.config_manager.get_db_path()
        if not db_path or not self.app.db_manager:
            self.app.notify("Путь к БД не найден", level="error")
            return
        self.reload_button.configure(state="disabled")

        def worker():
            try:
                if self.app.db_manager:
                    try:
                        self.app.db_manager.disconnect()
                    except Exception:
                        pass
                db_manager = self.app.create_db_repository(
                    db_path,
                    self.app.db_manager.access_password if self.app.db_manager else "",
                )

                def progress_callback(value, message, is_copying=False):
                    self.app.enqueue(("progress", value, message))

                success = db_manager.connect(progress_callback, force_reload=True)
                if success:
                    self.app.db_manager = db_manager
                    self.app.enqueue(("reload_done", True, "БД успешно перезагружена"))
                else:
                    self.app.enqueue(("reload_done", False, "Ошибка при перезагрузке БД"))
            except Exception as exc:
                self.app.logger.error("Reload failed", exc_info=True)
                self.app.enqueue(("reload_done", False, f"Ошибка: {exc}"))

        threading.Thread(target=worker, daemon=True).start()

    def on_export(self) -> None:
        self.export_to_excel()

    def on_back(self) -> None:
        self.app.show_frame("table_select")

    def on_clear_filters(self) -> None:
        self.applied_filters = {}
        self.pending_filter_selections = {}
        self.current_page = 0
        self.perform_search({})

    # -- Filter management -----------------------------------------------------

    def load_filter_values(self, table_name: str, col_name: str, listbox: tk.Listbox) -> None:
        def worker():
            try:
                values = self.app.db_manager.get_unique_values(table_name, col_name) if self.app.db_manager else []
                self.app.enqueue(("filter_items_loaded", col_name, values, listbox))
            except Exception:
                self.app.enqueue(("filter_items_loaded", col_name, [], listbox))

        threading.Thread(target=worker, daemon=True).start()

    def on_filter_items_loaded(self, column_name: str, values: List[str], listbox: tk.Listbox) -> None:
        table_name = self.app.selected_table
        if not table_name:
            return
        is_obimp = table_name.lower() == OBIMP_TABLE_NAME

        if column_name not in self.filter_value_mapping:
            self.filter_value_mapping[column_name] = {}

        items = []
        seen_accounts: set = set()
        for val in values:
            original = str(val).strip()
            if not original or original in ("", "None", "null"):
                continue
            display = original
            if is_obimp:
                if column_name == "msg_dt":
                    try:
                        ts = int(float(original))
                        display = datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
                    except (ValueError, OSError, OverflowError, TypeError):
                        pass
                elif column_name in ("sndr_account", "rcvr_account"):
                    if original in seen_accounts:
                        continue
                    seen_accounts.add(original)
                    fio = self.app.db_manager.get_cached_user_fio(original) if self.app.db_manager else None
                    display = f"{fio} ({original})" if fio else original

            self.filter_value_mapping[column_name][display] = original
            items.append(display)

        listbox.configure(state="normal")
        listbox.delete(0, tk.END)
        for item in items:
            listbox.insert(tk.END, item)

        pending = self.pending_filter_selections.get(column_name, [])
        if pending:
            mapping = self.filter_value_mapping.get(column_name, {})
            display_values = [dv for dv, ov in mapping.items() if ov in pending]
            for idx, value in enumerate(items):
                if value in display_values:
                    listbox.selection_set(idx)

    def apply_saved_filters_to_widgets(self, widgets: Dict[str, Tuple[str, tk.Widget]]) -> None:
        table_name = self.app.selected_table
        if not table_name:
            return
        is_obimp = table_name.lower() == OBIMP_TABLE_NAME
        self.pending_filter_selections = {}
        for col in self.app.table_columns:
            cn = col["name"]
            saved = self.applied_filters.get(cn, [])
            wi = widgets.get(cn)
            if not wi:
                continue
            wtype, widget = wi
            if is_obimp and cn in ("msg_text", "msg_dt") and wtype == "entry":
                if saved:
                    widget.delete(0, tk.END)
                    widget.insert(0, saved[0])
            elif wtype == "listbox" and saved:
                self.pending_filter_selections[cn] = saved

    def apply_filters_from_window(self, window: FiltersWindow) -> None:
        filters = self._collect_filters_from_widgets(window.widgets)
        self.applied_filters = filters
        self.pending_filter_selections = {}
        self.current_page = 0
        self.perform_search(filters)

    def _collect_filters_from_widgets(self, widgets: Dict[str, Tuple[str, tk.Widget]]) -> Dict[str, List[str]]:
        filters: Dict[str, List[str]] = {}
        table_name = self.app.selected_table
        if not table_name:
            return filters
        is_obimp = table_name.lower() == OBIMP_TABLE_NAME
        for col in self.app.table_columns:
            cn = col["name"]
            wi = widgets.get(cn)
            if not wi:
                continue
            wtype, widget = wi
            if is_obimp and cn in ("msg_text", "msg_dt") and wtype == "entry":
                v = widget.get().strip()
                if v:
                    filters[cn] = [v]
            elif wtype == "listbox":
                selected = widget.curselection()
                if selected:
                    mapping = self.filter_value_mapping.get(cn, {})
                    orig_vals = [mapping.get(widget.get(i), widget.get(i)) for i in selected]
                    if orig_vals:
                        filters[cn] = orig_vals
        return filters

    # -- Search ----------------------------------------------------------------

    def perform_search(self, filters: Dict[str, List[str]]) -> None:
        self.current_search_filters = filters.copy()
        table_name = self.app.selected_table
        if not table_name or not self.app.db_manager:
            return
        offset = int(self.current_page * self.page_size)
        limit = int(self.page_size)
        is_obimp = table_name.lower() == OBIMP_TABLE_NAME
        if is_obimp:
            self.show_loading("Загрузка переписок...")

        def worker():
            try:
                pf = self._process_filters_for_search(filters, table_name)
                tc = self.app.db_manager.count_records(table_name, pf)
                results = self.app.db_manager.search_records(table_name, pf, limit=limit, offset=offset)
                if not results and offset == 0 and tc > 0:
                    time.sleep(0.5)
                    results = self.app.db_manager.search_records(table_name, pf, limit=limit, offset=offset)
                self.app.enqueue(("search_results", tc, results, is_obimp))
            except Exception:
                self.app.enqueue(("search_results", 0, [], is_obimp))

        threading.Thread(target=worker, daemon=True).start()

    def on_search_results(self, total_count: int, results: List[Tuple], is_obimp: bool) -> None:
        if is_obimp:
            self.hide_loading()
        self.total_count = total_count
        self.current_raw_results = results
        self.current_results = results
        self.update_pagination_info(total_count)
        self.update_results(results)

    def _process_filters_for_search(self, filters: Dict[str, List[str]], table_name: str) -> Dict[str, List[str]]:
        processed = {}
        is_obimp = table_name.lower() == OBIMP_TABLE_NAME
        for column, values in filters.items():
            pv = []
            for v in values:
                if is_obimp and column in ("sndr_account", "rcvr_account") and " (" in str(v):
                    pv.append(str(v).strip().split(" (")[1].rstrip(")"))
                else:
                    pv.append(v)
            processed[column] = pv
        return processed

    # -- Pagination ------------------------------------------------------------

    def update_pagination_info(self, total_count: int) -> None:
        self.total_count = total_count
        tp = max(1, (total_count + self.page_size - 1) // self.page_size)
        cp = self.current_page + 1
        self.page_label_var.set(f"Страница {cp} из {tp} (Всего: {total_count})")
        self.first_button.configure(state="normal" if self.current_page > 0 else "disabled")
        self.prev_button.configure(state="normal" if self.current_page > 0 else "disabled")
        self.goto_button.configure(state="normal" if tp > 1 else "disabled")
        self.next_button.configure(state="normal" if cp < tp else "disabled")
        self.last_button.configure(state="normal" if cp < tp else "disabled")

    # -- Results / conversations -----------------------------------------------

    def update_results(self, results: List[Tuple]) -> None:
        table_name = self.app.selected_table
        is_obimp = table_name and table_name.lower() == OBIMP_TABLE_NAME
        columns = self.app.table_columns
        col_names = [c["name"] for c in columns]
        conversations = self._build_conversation_summaries(results, col_names) if is_obimp else []
        self._render_conversation_list(conversations)
        if conversations:
            keys = [c["key"] for c in conversations]
            if self.current_conversation_key and self.current_conversation_key in keys:
                self._select_conversation_by_key(self.current_conversation_key)
            else:
                self._select_conversation_by_key(conversations[0]["key"])
        else:
            self.current_conversation_key = None
            self._render_messages_text(
                "Нет переписок по текущим фильтрам" if is_obimp else "Чат доступен только для obimp_msgslog"
            )
        self.set_status(f"Найдено записей: {len(results)}")

    def _render_conversation_list(self, summaries: List[Dict[str, Any]]) -> None:
        for child in self.conversation_list_frame.winfo_children():
            child.destroy()
        self.conversation_index_to_key = {}
        self._conversation_cards = {}
        self._conversation_previews = []
        self._conversation_selected_key = None
        if not summaries:
            tk.Label(self.conversation_list_frame, text="Нет переписок по текущим фильтрам", bg=COSMIC_BG, fg=COSMIC_MUTED, anchor="w").pack(fill="x", padx=10, pady=10)
            return
        for idx, s in enumerate(summaries):
            self.conversation_index_to_key[idx] = s["key"]
            self._create_conversation_card(s)
        if self.current_conversation_key:
            self._highlight_conversation(self.current_conversation_key)

    def _create_conversation_card(self, summary: Dict[str, Any]) -> None:
        left, right = summary["participants"]
        ld = self._format_account_display(left, include_account_with_fio=False)
        rd = self._format_account_display(right, include_account_with_fio=False)
        count_display = str(summary.get("count", 0))
        time_display = self._format_timestamp(summary.get("last_dt"))

        base_bg = COSMIC_SURFACE
        card = tk.Frame(self.conversation_list_frame, bg=base_bg, highlightbackground=COSMIC_BORDER, highlightthickness=1, bd=0)
        card.pack(fill="x", padx=8, pady=(0, 10))
        header = tk.Frame(card, bg=base_bg)
        header.pack(fill="x", padx=12, pady=(10, 6))
        header.columnconfigure(0, weight=1)
        header.columnconfigure(1, weight=0)

        title = tk.Label(header, text=f"{ld} ↔ {rd}", bg=base_bg, fg=COSMIC_TEXT, font=("Helvetica", 10, "bold"), anchor="w")
        title.grid(row=0, column=0, sticky="w")
        right_meta = tk.Frame(header, bg=base_bg)
        right_meta.grid(row=0, column=1, sticky="e", padx=(8, 0))
        time_label = tk.Label(right_meta, text=time_display, bg=base_bg, fg=COSMIC_MUTED, font=("Helvetica", 9))
        time_label.pack(side="left", padx=(0, 6))
        count_badge = tk.Label(header, text=count_display, bg="#1f2937", fg=COSMIC_TEXT, font=("Helvetica", 9, "bold"), padx=8, pady=2)
        count_badge.pack(in_=right_meta, side="left")

        preview_text = self._format_preview_text(summary.get("last_text", ""))
        preview = tk.Label(card, text=preview_text, bg=base_bg, fg=COSMIC_MUTED, font=self._preview_font, anchor="w", justify="left", wraplength=self._preview_wrap_px)
        preview.pack(fill="x", padx=12, pady=(0, 12))

        key = summary["key"]
        self._conversation_cards[key] = {
            "card": card, "header": header, "title": title,
            "count": count_badge, "time": time_label, "meta": right_meta,
            "preview": preview, "bg": base_bg,
        }
        self._conversation_previews.append((preview, summary.get("last_text", "")))
        for w in (card, header, title, count_badge, preview, time_label, right_meta):
            w.bind("<Button-1>", lambda _e, k=key: self._select_conversation_by_key(k))

    def _highlight_conversation(self, key: str) -> None:
        if self._conversation_selected_key == key:
            return
        for k, ws in self._conversation_cards.items():
            self._apply_conversation_style(ws, k == key)
        self._conversation_selected_key = key

    def _apply_conversation_style(self, ws: Dict[str, Any], selected: bool) -> None:
        bg = "#1e293b" if selected else ws.get("bg", COSMIC_SURFACE)
        bc = "#38bdf8" if selected else COSMIC_BORDER
        ws["card"].configure(bg=bg, highlightbackground=bc)
        for k in ("header", "title", "preview", "meta", "time"):
            ws[k].configure(bg=bg)
        ws["count"].configure(bg="#1d4ed8" if selected else "#1f2937")

    def _select_conversation_by_key(self, key: str) -> None:
        self.current_conversation_key = key
        self._highlight_conversation(key)
        self._load_conversation_messages(key)

    # -- Conversation messages -------------------------------------------------

    def _load_conversation_messages(self, conversation_key: str) -> None:
        table_name = self.app.selected_table
        if not table_name or table_name.lower() != OBIMP_TABLE_NAME or not self.app.db_manager:
            self._render_messages_text("Чат доступен только для obimp_msgslog")
            return
        self.show_loading("Загрузка переписки...")

        def worker():
            try:
                messages = self._fetch_conversation_messages(conversation_key)
                self.app.enqueue(("conversation_messages_loaded", conversation_key, messages, None))
            except Exception as exc:
                self.app.enqueue(("conversation_messages_loaded", conversation_key, [], f"Ошибка: {exc}"))

        threading.Thread(target=worker, daemon=True).start()

    def _fetch_conversation_messages(self, key: str) -> List[Dict[str, Any]]:
        table_name = self.app.selected_table
        if not table_name or not self.app.db_manager:
            return []
        left, right = key.split("|", 1) if "|" in key else (key, key)
        if left == right:
            filters = {"sndr_account": [left], "rcvr_account": [right]}
        else:
            filters = {"sndr_account": [left, right], "rcvr_account": [left, right]}
        pf = self._process_filters_for_search(filters, table_name)
        tc = self.app.db_manager.count_records(table_name, pf)
        if tc <= 0:
            return []
        rows = self.app.db_manager.search_records(table_name, pf, limit=tc, offset=0)
        col_names = [c["name"] for c in self.app.table_columns]
        return self._collect_messages_from_rows(rows, key, col_names)

    def _render_messages_text(self, text: str) -> None:
        self.messages_text.configure(state="normal")
        self.messages_text.delete("1.0", tk.END)
        self.messages_text.insert(tk.END, text)
        self.messages_text.configure(state="disabled")

    def _render_messages_list(self, messages: List[Dict[str, Any]], key: str) -> None:
        _, right_p = key.split("|", 1) if "|" in key else ("", key)
        self.messages_text.configure(state="normal")
        self.messages_text.delete("1.0", tk.END)
        current_date = None
        for msg in messages:
            dl = self._format_date_separator(msg.get("timestamp"))
            if dl and dl != current_date:
                self.messages_text.insert(tk.END, f"{dl}\n", "date_separator")
                current_date = dl
            sd = self._format_account_display(msg["sender"])
            rd_disp = self._format_account_display(msg["receiver"])
            tag = "outgoing" if msg["sender"] == right_p else "incoming"
            if sd or rd_disp:
                self.messages_text.insert(tk.END, f"{sd} -> {rd_disp}\n", ("header", tag))
            body = msg["text"] or "Пустое сообщение"
            self.messages_text.insert(tk.END, f"{body}\n", tag)
            if msg["time_display"]:
                self.messages_text.insert(tk.END, f"{msg['time_display']}\n", ("meta", tag))
            self.messages_text.insert(tk.END, "\n", "gap")
        self.messages_text.configure(state="disabled")
        self.messages_text.see(tk.END)

    def on_conversation_messages_loaded(self, key: str, messages: List[Dict[str, Any]], error: Optional[str]) -> None:
        if key != self.current_conversation_key:
            return
        self.hide_loading()
        if error:
            self.app.notify(error, level="error")
            self._render_messages_text("Не удалось загрузить сообщения")
            return
        if not messages:
            self._render_messages_text("Нет сообщений в переписке")
            return
        self._render_messages_list(messages, key)

    # -- Conversation data helpers ---------------------------------------------

    def _collect_messages_from_rows(self, rows: List[Tuple], key: str, col_names: List[str]) -> List[Dict[str, Any]]:
        idx = self._get_col_indexes(col_names)
        if idx["sndr"] is None or idx["rcvr"] is None:
            return []
        _, rp = key.split("|", 1) if "|" in key else ("", key)
        messages = []
        for row in rows:
            sender = self._norm(row[idx["sndr"]] if idx["sndr"] < len(row) else None)
            receiver = self._norm(row[idx["rcvr"]] if idx["rcvr"] < len(row) else None)
            if not sender or not receiver:
                continue
            parts = sorted([sender, receiver])
            if f"{parts[0]}|{parts[1]}" != key:
                continue
            mt = ""
            if idx["msg_text"] is not None and idx["msg_text"] < len(row):
                mt = "" if row[idx["msg_text"]] is None else str(row[idx["msg_text"]])
            dt_val = row[idx["msg_dt"]] if idx["msg_dt"] is not None and idx["msg_dt"] < len(row) else None
            ts = self._parse_ts(dt_val) or 0
            messages.append({
                "sender": sender, "receiver": receiver, "text": mt,
                "timestamp": ts, "time_display": self._format_timestamp(dt_val),
                "right_participant": rp,
            })
        messages.sort(key=lambda m: m["timestamp"])
        return messages

    def _build_conversation_summaries(self, results: List[Tuple], col_names: List[str]) -> List[Dict[str, Any]]:
        idx = self._get_col_indexes(col_names)
        if idx["sndr"] is None or idx["rcvr"] is None:
            return []
        convos: Dict[str, Dict[str, Any]] = {}
        for row in results:
            sender = self._norm(row[idx["sndr"]] if idx["sndr"] < len(row) else None)
            receiver = self._norm(row[idx["rcvr"]] if idx["rcvr"] < len(row) else None)
            if not sender or not receiver:
                continue
            parts = sorted([sender, receiver])
            key = f"{parts[0]}|{parts[1]}"
            mt = ""
            if idx["msg_text"] is not None and idx["msg_text"] < len(row):
                mt = "" if row[idx["msg_text"]] is None else str(row[idx["msg_text"]])
            dt_val = row[idx["msg_dt"]] if idx["msg_dt"] is not None and idx["msg_dt"] < len(row) else None
            ts = self._parse_ts(dt_val) or 0
            if key not in convos or ts >= convos[key]["last_ts"]:
                count = self._get_conversation_count(parts[0], parts[1])
                convos[key] = {
                    "key": key, "participants": parts,
                    "last_ts": ts, "last_dt": dt_val, "last_text": mt,
                    "last_sender": sender, "last_receiver": receiver, "count": count,
                }
        return sorted(convos.values(), key=lambda c: c["last_ts"], reverse=True)

    def _get_col_indexes(self, col_names: List[str]) -> Dict[str, Optional[int]]:
        def _idx(name):
            return col_names.index(name) if name in col_names else None
        return {"sndr": _idx("sndr_account"), "rcvr": _idx("rcvr_account"), "msg_text": _idx("msg_text"), "msg_dt": _idx("msg_dt")}

    def _get_conversation_count(self, left: str, right: str) -> int:
        key = "|".join(sorted([left, right]))
        if key in self.conversation_count_cache:
            return self.conversation_count_cache[key]
        table_name = self.app.selected_table
        if not table_name or not self.app.db_manager:
            return 0
        filters = {"sndr_account": [left], "rcvr_account": [right]} if left == right else {"sndr_account": [left, right], "rcvr_account": [left, right]}
        try:
            count = self.app.db_manager.count_records(table_name, filters)
        except Exception:
            count = 0
        self.conversation_count_cache[key] = count
        return count

    # -- AD credentials dialog -------------------------------------------------

    def _show_ad_credentials_dialog(self) -> None:
        top = tk.Toplevel(self)
        top.title("Active Directory")
        top.geometry("520x320")
        top.transient(self.winfo_toplevel())
        top.grab_set()
        top.configure(bg=COSMIC_BG)

        container = ttk.Frame(top, padding=16, style="Cosmic.Modal.TFrame")
        container.pack(fill="both", expand=True)
        header = ttk.Frame(container, style="Cosmic.Modal.TFrame")
        header.pack(fill="x", pady=(0, 12))
        ttk.Label(header, text="Active Directory", style="Cosmic.Modal.Header.TLabel").pack(anchor="w")
        ttk.Label(header, text="Введите учетные данные для загрузки ФИО", style="Cosmic.Modal.Subtitle.TLabel").pack(anchor="w", pady=(4, 0))

        card = tk.Frame(container, bg=COSMIC_SURFACE, highlightbackground=COSMIC_BORDER, highlightthickness=1)
        card.pack(fill="x", pady=(0, 12))
        tk.Label(card, text="Имя пользователя (ДОМЕН\\имя_пользователя)", bg=COSMIC_SURFACE, fg=COSMIC_TEXT).pack(anchor="w", padx=12, pady=(12, 4))
        username_var = tk.StringVar(value=self.app.config_manager.get_ad_username() or "")
        username_entry = ttk.Entry(card, textvariable=username_var, style="Cosmic.TEntry")
        username_entry.pack(fill="x", padx=12, pady=(0, 12))
        tk.Label(card, text="Пароль", bg=COSMIC_SURFACE, fg=COSMIC_TEXT).pack(anchor="w", padx=12, pady=(0, 4))
        password_var = tk.StringVar()
        ttk.Entry(card, textvariable=password_var, show="*", style="Cosmic.TEntry").pack(fill="x", padx=12, pady=(0, 12))

        def save():
            u, p = username_var.get().strip(), password_var.get().strip()
            if not u:
                self.app.notify("Введите имя пользователя", level="error")
                return
            if not p:
                self.app.notify("Введите пароль", level="error")
                return
            self.app.config_manager.set_ad_username(u)
            self.app.config_manager.set_ad_credentials(u, p)
            if self.app.db_manager:
                self.app.db_manager.set_ad_credentials(u, p)
            top.destroy()
            self._do_fetch()

        actions = ttk.Frame(container, style="Cosmic.Toolbar.TFrame", padding=10)
        actions.pack(fill="x")
        ttk.Button(actions, text="Сохранить", style="Cosmic.TButton", command=save).pack(side="left", fill="x", expand=True, padx=(0, 6))
        ttk.Button(actions, text="Отмена", command=top.destroy, style="TButton").pack(side="left", fill="x", expand=True, padx=(6, 0))
        username_entry.focus()

    def _do_fetch(self) -> None:
        self.fetch_ad_data(self.applied_filters)

    def fetch_ad_data(self, filters: Dict[str, List[str]]) -> None:
        table_name = self.app.selected_table
        if not table_name or table_name.lower() != OBIMP_TABLE_NAME:
            return
        self.show_loading("Загрузка данных из Active Directory...")

        def worker():
            try:
                pf = self._process_filters_for_search(filters, table_name)
                offset = int(self.current_page * self.page_size)
                results = self.app.db_manager.search_records(table_name, pf, limit=self.page_size, offset=offset)
                col_names = [c["name"] for c in self.app.table_columns]
                sndr_idx = col_names.index("sndr_account") if "sndr_account" in col_names else None
                rcvr_idx = col_names.index("rcvr_account") if "rcvr_account" in col_names else None
                unique = set()
                for row in results:
                    for ci in (sndr_idx, rcvr_idx):
                        if ci is not None and ci < len(row):
                            v = str(row[ci]).strip() if row[ci] else ""
                            if v and v not in ("", "None", "null"):
                                unique.add(v)
                for acc in unique:
                    if not self.app.db_manager.is_user_cached(acc):
                        self.app.db_manager.resolve_user_fio(acc)
                self.app.enqueue(("ad_fetch_done", results, None))
            except Exception as exc:
                self.app.enqueue(("ad_fetch_done", [], f"Ошибка AD: {exc}"))

        threading.Thread(target=worker, daemon=True).start()

    def on_ad_fetch_done(self, results: List[Tuple], error: Optional[str]) -> None:
        self.hide_loading()
        if error:
            self.app.notify(error, level="error")
        else:
            self.update_results(results)

    def on_reload_done(self, success: bool, message: str) -> None:
        self.reload_button.configure(state="normal")
        if success:
            self.app.notify(message, level="info")
            self.current_page = 0
            self.perform_search(self.applied_filters)
        else:
            self.app.notify(message, level="error")

    # -- Export ----------------------------------------------------------------

    def export_to_excel(self) -> None:
        if not OPENPYXL_AVAILABLE:
            self.app.notify("openpyxl не установлен", level="error")
            return
        table_name = self.app.selected_table
        if not table_name:
            return
        filters = self.current_search_filters.copy()

        def worker():
            try:
                is_obimp = table_name.lower() == OBIMP_TABLE_NAME
                ef = filters
                if is_obimp and self.current_conversation_key:
                    left, right = (self.current_conversation_key.split("|", 1) if "|" in self.current_conversation_key else (self.current_conversation_key, self.current_conversation_key))
                    ef = {"sndr_account": [left], "rcvr_account": [right]} if left == right else {"sndr_account": [left, right], "rcvr_account": [left, right]}

                pf = self._process_filters_for_search(ef, table_name)
                tc = self.app.db_manager.count_records(table_name, pf)
                all_rows = self.app.db_manager.search_records(table_name, pf, limit=tc, offset=0)
                if not all_rows:
                    self.app.enqueue(("export_done", False, "Нет данных для экспорта"))
                    return

                col_names = [c["name"] for c in self.app.table_columns]
                sndr_idx = col_names.index("sndr_account") if "sndr_account" in col_names else None
                rcvr_idx = col_names.index("rcvr_account") if "rcvr_account" in col_names else None

                wb = Workbook()
                ws = wb.active
                ws.title = "Экспорт"
                ws.append(col_names)

                def sanitize(v):
                    return re.sub(r"[\x00-\x08\x0B\x0C\x0E-\x1F\x7F-\x9F]", "", v) if v else v

                for row in all_rows:
                    rl = list(row)
                    if is_obimp:
                        for ci in (sndr_idx, rcvr_idx):
                            if ci is not None and ci < len(rl):
                                acc = str(rl[ci]).strip() if rl[ci] else ""
                                if acc and acc not in ("", "None", "null"):
                                    fio = self.app.db_manager.get_cached_user_fio(acc)
                                    if fio:
                                        rl[ci] = f"{fio} ({acc})"
                        if "msg_dt" in col_names:
                            mi = col_names.index("msg_dt")
                            if mi < len(rl) and rl[mi] is not None:
                                try:
                                    rl[mi] = datetime.fromtimestamp(int(float(rl[mi]))).strftime("%Y-%m-%d %H:%M:%S")
                                except (ValueError, OSError, OverflowError, TypeError):
                                    pass
                    ws.append(["" if c is None else sanitize(str(c)) for c in rl])

                ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                fn = f"Export_{table_name}_{ts}.xlsx"
                wb.save(Path.cwd() / fn)
                self.app.enqueue(("export_done", True, f"Экспортировано {len(all_rows)} записей в {fn}"))
            except Exception as exc:
                self.app.enqueue(("export_done", False, f"Ошибка экспорта: {exc}"))

        threading.Thread(target=worker, daemon=True).start()

    # -- Formatting helpers ----------------------------------------------------

    @staticmethod
    def _norm(value: Any) -> str:
        if value is None:
            return ""
        s = str(value).strip()
        return "" if s in ("", "None", "null") else s

    @staticmethod
    def _parse_ts(value: Any) -> Optional[int]:
        if value is None:
            return None
        try:
            return int(float(value))
        except (ValueError, TypeError):
            pass
        if isinstance(value, str):
            try:
                return int(datetime.strptime(value.strip(), "%Y-%m-%d %H:%M:%S").timestamp())
            except (ValueError, TypeError):
                return None
        return None

    def _format_timestamp(self, value: Any) -> str:
        ts = self._parse_ts(value)
        if ts is None:
            return ""
        try:
            return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
        except (OSError, OverflowError, ValueError):
            return ""

    def _format_account_display(self, account: str, include_account_with_fio: bool = True) -> str:
        if not account:
            return ""
        if self.app.db_manager:
            fio = self.app.db_manager.get_cached_user_fio(account)
            if fio:
                return f"{fio} ({account})" if include_account_with_fio else fio
        return account

    def _format_date_separator(self, timestamp: Any) -> str:
        if not timestamp:
            return ""
        try:
            return datetime.fromtimestamp(int(float(timestamp))).strftime("── %d.%m.%Y ──")
        except (ValueError, TypeError, OSError, OverflowError):
            return ""

    def _format_preview_text(self, text: str) -> str:
        clean = " ".join(str(text).split())
        if not clean:
            return "Без текста"
        cw = max(1, self._preview_font.measure("0"))
        cpl = max(20, int(self._preview_wrap_px / cw))
        lines = textwrap.wrap(clean, width=cpl)
        if len(lines) > 5:
            lines = lines[:5]
            lines[-1] = f"{lines[-1].rstrip('.')}..."
        return "\n".join(lines)

    def _update_conversation_previews(self) -> None:
        for label, raw in self._conversation_previews:
            label.configure(text=self._format_preview_text(raw))

    # -- Canvas / scroll helpers -----------------------------------------------

    def _on_conversation_canvas_configure(self, event: tk.Event) -> None:
        self.conversation_canvas.itemconfigure(self.conversation_window, width=event.width)
        self._preview_wrap_px = max(160, event.width - 40)
        self._update_conversation_previews()

    def _bind_conversation_mousewheel(self, _event: tk.Event) -> None:
        self.conversation_canvas.bind_all("<MouseWheel>", self._on_conversation_mousewheel)

    def _unbind_conversation_mousewheel(self, _event: tk.Event) -> None:
        self.conversation_canvas.unbind_all("<MouseWheel>")

    def _on_conversation_mousewheel(self, event: tk.Event) -> None:
        if self.conversation_canvas.winfo_height() > 0:
            self.conversation_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
