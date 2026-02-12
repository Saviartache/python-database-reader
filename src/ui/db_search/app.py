"""Main application controller for the database search UI (Single Responsibility)."""

from __future__ import annotations

import queue
import threading
from typing import Optional, List, Dict, Tuple, Any

import tkinter as tk
from tkinter import messagebox

from ...config.settings import Settings
from ...core.logger import get_logger
from ...infrastructure.config_storage import ConfigManager
from ...infrastructure.active_directory import ADManager, ADCache
from ...domain.db_search.repository import SearchDatabaseRepository
from ..theme import COSMIC_BG, setup_styles


class DatabaseSearchApp:
    """Top-level application orchestrator — owns the main window and frames."""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Yulija Chat")
        self.root.geometry("1200x800")
        self.root.minsize(1000, 700)
        self.root.configure(bg=COSMIC_BG)

        setup_styles(self.root)

        self.logger = get_logger("ui.db_search.app")
        self.config_manager = ConfigManager()
        self.db_manager: Optional[SearchDatabaseRepository] = None
        self.selected_table: Optional[str] = None
        self.table_columns: List[Dict[str, Any]] = []

        self._ui_queue: queue.Queue = queue.Queue()
        self._frames: Dict[str, Any] = {}
        self._active_frame: Optional[str] = None

        # Lazy imports to avoid circular references
        from .connect_frame import ConnectFrame
        from .table_select_frame import TableSelectFrame
        from .search_frame import SearchFrame

        self._frames["connect"] = ConnectFrame(self, self.root)
        self._frames["table_select"] = TableSelectFrame(self, self.root)
        self._frames["search"] = SearchFrame(self, self.root)

        self.show_frame("connect")
        self.root.after(100, self._process_ui_queue)

    def run(self) -> None:
        self.root.mainloop()

    # -- Frame navigation ------------------------------------------------------

    def show_frame(self, name: str) -> None:
        for frame in self._frames.values():
            frame.pack_forget()
        self._frames[name].pack(fill="both", expand=True)
        self._active_frame = name

    # -- Event bus -------------------------------------------------------------

    def enqueue(self, payload: Tuple[Any, ...]) -> None:
        self._ui_queue.put(payload)

    def notify(self, message: str, level: str = "info") -> None:
        frame = self._frames.get(self._active_frame or "")
        if hasattr(frame, "set_status"):
            frame.set_status(message)
        if level == "error":
            messagebox.showerror("Ошибка", message, parent=self.root)
        elif level == "warning":
            messagebox.showwarning("Внимание", message, parent=self.root)

    def _process_ui_queue(self) -> None:
        try:
            while True:
                payload = self._ui_queue.get_nowait()
                event = payload[0]
                if event == "progress":
                    _, value, message = payload
                    self._frames["connect"].update_progress(value, message)
                elif event == "tables_loaded":
                    _, tables = payload
                    self._frames["table_select"].set_tables(tables)
                    self.show_frame("table_select")
                elif event == "connect_failed":
                    _, message = payload
                    self.notify(message, level="error")
                    self._frames["connect"].reset_ui()
                elif event == "filter_items_loaded":
                    _, col_name, values, listbox = payload
                    self._frames["search"].on_filter_items_loaded(col_name, values, listbox)
                elif event == "search_results":
                    _, total_count, results, is_obimp = payload
                    self._frames["search"].on_search_results(total_count, results, is_obimp)
                elif event == "ad_fetch_done":
                    _, results, error_message = payload
                    self._frames["search"].on_ad_fetch_done(results, error_message)
                elif event == "conversation_messages_loaded":
                    _, conv_key, messages, error_message = payload
                    self._frames["search"].on_conversation_messages_loaded(
                        conv_key, messages, error_message
                    )
                elif event == "reload_done":
                    _, success, message = payload
                    self._frames["search"].on_reload_done(success, message)
                elif event == "export_done":
                    _, success, message = payload
                    if success:
                        self.notify(message, level="info")
                    else:
                        self.notify(message, level="error")
        except queue.Empty:
            pass
        self.root.after(100, self._process_ui_queue)

    # -- Factory ---------------------------------------------------------------

    def create_db_repository(
        self, db_path: str, access_password: str
    ) -> SearchDatabaseRepository:
        """Create a new SearchDatabaseRepository with current AD credentials."""
        ad_creds = self.config_manager.get_ad_credentials()
        ad_username = ad_creds.get("username") if ad_creds else None
        ad_password = ad_creds.get("password") if ad_creds else None

        env_user = Settings.get_ad_username()
        env_pass = Settings.get_ad_password()
        if env_user and not ad_username:
            ad_username = env_user
        if env_pass and not ad_password:
            ad_password = env_pass

        return SearchDatabaseRepository(
            db_path,
            user_resolver=ADManager(username=ad_username, password=ad_password),
            cache=ADCache(),
            access_password=access_password,
        )

    # -- Connect workflow ------------------------------------------------------

    def start_connect(self, db_path: str, password: str, force_reload: bool) -> None:
        def worker():
            try:
                db_manager = self.create_db_repository(db_path, password)

                def progress_callback(value: int, message: str, is_copying: bool = False):
                    self.enqueue(("progress", value, message))

                success = db_manager.connect(progress_callback, force_reload=force_reload)
                if success:
                    self.config_manager.set_db_path(db_path)
                    tables = db_manager.get_tables()
                    self.db_manager = db_manager
                    self.enqueue(("tables_loaded", tables))
                else:
                    self.enqueue(("connect_failed", "Ошибка подключения"))
            except Exception as exc:
                self.logger.error("Connect failed", exc_info=True)
                self.enqueue(("connect_failed", f"Ошибка подключения: {exc}"))

        threading.Thread(target=worker, daemon=True).start()
