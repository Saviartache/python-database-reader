"""Access records application UI (Single Responsibility — presentation only)."""

from pathlib import Path
from typing import Optional, Set, List, Tuple
from datetime import datetime
import threading
import queue

import tkinter as tk
from tkinter import ttk, messagebox, filedialog

try:
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill
    from openpyxl.utils import get_column_letter

    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False

from ...domain.access_records.repository import AccessRecordsRepository
from ...domain.access_records.service import AccessRecordsService
from ...config.constants import (
    ACCESS_RECORDS_DB_NAME,
    EXCEL_HEADER_FILL_COLOR,
    EXCEL_HEADER_FONT_COLOR,
    EXCEL_HEADER_FONT_SIZE,
    EXCEL_COLUMN_WIDTH,
    DATETIME_EXPORT_FORMAT,
)


class AccessRecordsApp:
    """Tkinter GUI for searching and managing access records."""

    def __init__(self, data_dir: Optional[Path] = None):
        self.data_dir = data_dir or Path.cwd()
        self.db_path = self.data_dir / ACCESS_RECORDS_DB_NAME

        repository = AccessRecordsRepository(self.db_path)
        self.service = AccessRecordsService(repository, self.data_dir)

        self.all_names: Set[str] = set()
        self.selected_dates: Set[str] = set()
        self.selected_names: Set[str] = set()
        self.current_results: List[Tuple[str, str, str, str, str, str]] = []
        self.db_loaded = False

        self.root = tk.Tk()
        self.root.title("Поиск записей доступа")
        self.root.geometry("1200x800")
        self.root.minsize(1000, 700)

        self._ui_queue: queue.Queue = queue.Queue()
        self._build_ui()
        self.root.after(100, self._process_ui_queue)

    def run(self) -> None:
        self.root.mainloop()

    # -- UI construction -------------------------------------------------------

    def _build_ui(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Header.TLabel", font=("Helvetica", 14, "bold"))
        style.configure("Section.TLabel", font=("Helvetica", 11, "bold"))
        style.configure("Accent.TButton", foreground="#ffffff", background="#2b6cb0")
        style.map("Accent.TButton", background=[("active", "#2c5282")])
        style.configure("Danger.TButton", foreground="#ffffff", background="#c53030")
        style.map("Danger.TButton", background=[("active", "#9b2c2c")])

        top_bar = ttk.Frame(self.root, padding=10)
        top_bar.pack(fill="x")
        ttk.Label(top_bar, text="Загрузка базы данных", style="Header.TLabel").pack(side="left")
        ttk.Button(top_bar, text="Считать БД", style="Accent.TButton", command=self.load_database).pack(side="left", padx=10)
        ttk.Button(top_bar, text="Обновить", command=self.refresh_data).pack(side="left")
        self.status_var = tk.StringVar(value="Нажмите кнопку для загрузки данных")
        ttk.Label(top_bar, textvariable=self.status_var).pack(side="left", padx=12)

        content = ttk.Frame(self.root)
        content.pack(fill="both", expand=True)
        left_panel = ttk.Frame(content, padding=10)
        right_panel = ttk.Frame(content, padding=10)
        left_panel.pack(side="left", fill="y")
        right_panel.pack(side="left", fill="both", expand=True)

        ttk.Label(left_panel, text="Режим поиска", style="Section.TLabel").pack(anchor="w")
        self.mode_var = tk.StringVar(value="date")
        ttk.Radiobutton(left_panel, text="По дате", variable=self.mode_var, value="date", command=self._on_mode_change).pack(anchor="w")
        ttk.Radiobutton(left_panel, text="По всем датам", variable=self.mode_var, value="all", command=self._on_mode_change).pack(anchor="w", pady=(0, 10))

        ttk.Label(left_panel, text="Даты", style="Section.TLabel").pack(anchor="w")
        self.dates_list = tk.Listbox(left_panel, height=8, selectmode="extended")
        self.dates_list.pack(fill="x", pady=(0, 10))

        ttk.Label(left_panel, text="ФИО", style="Section.TLabel").pack(anchor="w")
        self.names_search_var = tk.StringVar()
        search_entry = ttk.Entry(left_panel, textvariable=self.names_search_var)
        search_entry.pack(fill="x", pady=(0, 6))
        search_entry.bind("<KeyRelease>", lambda _: self.update_names_list())

        names_frame = ttk.Frame(left_panel)
        names_frame.pack(fill="both", expand=True)
        self.names_list = tk.Listbox(names_frame, height=18, selectmode="extended")
        ns = ttk.Scrollbar(names_frame, orient="vertical", command=self.names_list.yview)
        self.names_list.configure(yscrollcommand=ns.set)
        self.names_list.pack(side="left", fill="both", expand=True)
        ns.pack(side="right", fill="y")

        buttons = ttk.Frame(left_panel)
        buttons.pack(fill="x", pady=10)
        ttk.Button(buttons, text="Найти", style="Accent.TButton", command=self.perform_search).pack(fill="x", pady=(0, 6))
        ttk.Button(buttons, text="Нарушения", style="Danger.TButton", command=self.perform_violations_search).pack(fill="x", pady=(0, 6))
        ttk.Button(buttons, text="Экспорт в Excel", command=self.export_to_excel).pack(fill="x")

        ttk.Label(right_panel, text="Результаты", style="Section.TLabel").pack(anchor="w")
        columns = ("date", "time", "event", "name", "device", "details")
        self.tree = ttk.Treeview(right_panel, columns=columns, show="headings", selectmode="browse")
        headers = ["Дата", "Время", "Событие", "ФИО", "Устройство", "Детали"]
        for col, hdr in zip(columns, headers):
            self.tree.heading(col, text=hdr)
            self.tree.column(col, width=150, anchor="w")
        ts = ttk.Scrollbar(right_panel, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=ts.set)
        self.tree.pack(side="left", fill="both", expand=True)
        ts.pack(side="right", fill="y")

    # -- UI queue & data loading -----------------------------------------------

    def _process_ui_queue(self) -> None:
        try:
            while True:
                payload = self._ui_queue.get_nowait()
                event = payload[0]
                if event == "status":
                    self.status_var.set(payload[1])
                elif event == "loaded":
                    self.status_var.set(payload[1])
                    self.db_loaded = True
                    self.update_dates_list()
                    self.update_names_list()
                elif event == "results":
                    self.current_results = payload[1]
                    self._display_results(payload[1])
                    self.status_var.set(payload[2])
        except queue.Empty:
            pass
        self.root.after(100, self._process_ui_queue)

    def load_database(self) -> None:
        if not self.data_dir.exists():
            self.data_dir = Path(filedialog.askdirectory(title="Выберите папку с файлами"))
            if not self.data_dir:
                return

        def worker():
            self._ui_queue.put(("status", "Проверка файлов..."))
            txt_files = [f for f in self.data_dir.glob("*.txt") if f.name != "processed_files.txt"]
            if txt_files:
                self._ui_queue.put(("status", f"Найдено {len(txt_files)} файл(ов). Обработка..."))
                pc, tr, sr = self.service.process_new_files()
                msg = f"Обработано файлов: {pc}, новых записей: {tr}"
                if sr > 0:
                    msg += f", пропущено дубликатов: {sr}"
            else:
                msg = "Файлы не найдены. Загрузка данных из БД..."
            self.all_names = self.service._repo.get_all_names()
            dc = len(self.service._repo.get_all_dates())
            nc = len(self.all_names)
            msg += f" | Дат: {dc}, ФИО: {nc}"
            self._ui_queue.put(("loaded", msg))

        threading.Thread(target=worker, daemon=True).start()

    def refresh_data(self) -> None:
        if not self.db_loaded:
            self.status_var.set("Сначала загрузите базу данных")
            return
        pc, tr, sr = self.service.process_new_files()
        self.all_names = self.service._repo.get_all_names()
        self.update_dates_list()
        self.update_names_list()
        dc = len(self.service._repo.get_all_dates())
        nc = len(self.all_names)
        msg = f"Данные обновлены. Дат: {dc}, ФИО: {nc}"
        if pc > 0:
            msg += f". Обработано файлов: {pc}, новых записей: {tr}"
        self.status_var.set(msg)

    # -- List updates ----------------------------------------------------------

    def _on_mode_change(self) -> None:
        state = "normal" if self.mode_var.get() == "date" else "disabled"
        self.dates_list.configure(state=state)
        if self.mode_var.get() == "all":
            self.selected_dates.clear()

    def update_dates_list(self) -> None:
        self.dates_list.delete(0, tk.END)
        for d in sorted(self.service._repo.get_all_dates()):
            self.dates_list.insert(tk.END, d)

    def update_names_list(self) -> None:
        ft = self.names_search_var.get().strip().lower()
        self.names_list.delete(0, tk.END)
        for name in sorted(self.all_names):
            if ft and ft not in name.lower():
                continue
            self.names_list.insert(tk.END, name)

    # -- Search ----------------------------------------------------------------

    def perform_search(self) -> None:
        if not self.db_loaded:
            self.status_var.set("Сначала загрузите базу данных")
            return
        self.selected_dates = {self.dates_list.get(i) for i in self.dates_list.curselection()}
        self.selected_names = {self.names_list.get(i) for i in self.names_list.curselection()}
        names = self.selected_names or self.all_names
        dates = None
        if self.mode_var.get() == "date":
            if not self.selected_dates:
                self.status_var.set("Выберите хотя бы одну дату")
                return
            dates = self.selected_dates

        def worker():
            results = self.service._repo.search_records(names, dates)
            filtered = self.service.deduplicate_results(results)
            formatted = []
            for row in filtered:
                rd, dt, ev, nm, dv, dl = row
                tp = dt.split(" ", 1)[1] if " " in dt else dt
                formatted.append((rd or "", tp, ev, nm, dv, dl))
            self._ui_queue.put(("results", formatted, f"Найдено записей: {len(formatted)}"))

        threading.Thread(target=worker, daemon=True).start()

    def perform_violations_search(self) -> None:
        if not self.db_loaded:
            self.status_var.set("Сначала загрузите базу данных")
            return
        self.selected_dates = {self.dates_list.get(i) for i in self.dates_list.curselection()}
        self.selected_names = {self.names_list.get(i) for i in self.names_list.curselection()}
        names = self.selected_names or self.all_names
        dates = None
        if self.mode_var.get() == "date":
            if not self.selected_dates:
                self.status_var.set("Выберите хотя бы одну дату")
                return
            dates = self.selected_dates

        def worker():
            results = self.service._repo.search_records(names, dates)
            filtered = self.service.deduplicate_results(results)
            violations = []
            for row in filtered:
                rd, dt, ev, nm, dv, dl = row
                tp = dt.split(" ", 1)[1] if " " in dt else dt
                if self.service.is_time_violation(tp):
                    violations.append((rd or "", tp, ev, nm, dv, dl))
            self._ui_queue.put(("results", violations, f"Найдено нарушений: {len(violations)}"))

        threading.Thread(target=worker, daemon=True).start()

    def _display_results(self, results: List[Tuple[str, str, str, str, str, str]]) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        for row in results:
            self.tree.insert("", tk.END, values=row)

    # -- Export ----------------------------------------------------------------

    def export_to_excel(self) -> None:
        if not OPENPYXL_AVAILABLE:
            messagebox.showerror("Ошибка", "Библиотека openpyxl не установлена.")
            return
        if not self.current_results:
            messagebox.showwarning("Экспорт", "Нет данных для экспорта.")
            return
        try:
            wb = Workbook()
            ws = wb.active
            ws.title = "Отчет"
            header_fill = PatternFill(start_color=EXCEL_HEADER_FILL_COLOR, end_color=EXCEL_HEADER_FILL_COLOR, fill_type="solid")
            header_font = Font(bold=True, color=EXCEL_HEADER_FONT_COLOR, size=EXCEL_HEADER_FONT_SIZE)
            headers = ["Дата", "Время", "Событие", "ФИО", "Устройство", "Детали"]
            for cn, hdr in enumerate(headers, 1):
                cell = ws.cell(row=1, column=cn)
                cell.value = hdr
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal="center", vertical="center")
            for rn, rd in enumerate(self.current_results, 2):
                for cn, val in enumerate(rd, 1):
                    cell = ws.cell(row=rn, column=cn)
                    cell.value = val
                    cell.alignment = Alignment(horizontal="left", vertical="center")
            for cn in range(1, len(headers) + 1):
                ws.column_dimensions[get_column_letter(cn)].width = EXCEL_COLUMN_WIDTH

            if not self.selected_names:
                ns = "Все"
            else:
                nl = sorted(self.selected_names)
                if len(nl) == 1:
                    ns = nl[0].replace(" ", "_").replace(".", "")[:30]
                elif len(nl) <= 3:
                    ns = "_".join(n.replace(" ", "_").replace(".", "")[:15] for n in nl[:3])
                else:
                    ns = f"{len(nl)}_человек"

            ts = datetime.now().strftime(DATETIME_EXPORT_FORMAT)
            fn = f"Отчет_{ns}_{ts}.xlsx"
            fp = self.data_dir / fn
            wb.save(fp)
            messagebox.showinfo("Экспорт", f"Экспорт выполнен: {fn}")
        except Exception as exc:
            messagebox.showerror("Ошибка экспорта", f"Ошибка при экспорте: {exc}")
