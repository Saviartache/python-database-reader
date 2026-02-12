"""Connect frame — database connection UI (Single Responsibility)."""

from __future__ import annotations

from typing import TYPE_CHECKING, List, Dict, Tuple, Any

import tkinter as tk
from tkinter import ttk, filedialog

from ..theme import COSMIC_BG, COSMIC_PANEL, COSMIC_TEXT, COSMIC_MUTED, COSMIC_BORDER
from ..components.starfield import StarfieldMixin
from ...config.settings import Settings

if TYPE_CHECKING:
    from .app import DatabaseSearchApp


class ConnectFrame(ttk.Frame, StarfieldMixin):
    def __init__(self, app: DatabaseSearchApp, parent: tk.Misc):
        super().__init__(parent)
        self.app = app

        self.canvas = tk.Canvas(self, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        card_bg = COSMIC_PANEL
        card_border = COSMIC_BORDER
        self.card = tk.Frame(
            self.canvas, bg=card_bg,
            highlightbackground=card_border, highlightthickness=1,
        )
        self.card_window = self.canvas.create_window(0, 0, window=self.card, anchor="center")

        container = tk.Frame(self.card, bg=card_bg, padx=28, pady=24)
        container.grid(row=0, column=0, sticky="nsew")

        tk.Label(
            container, text="Yulija Chat", bg=card_bg, fg=COSMIC_TEXT,
            font=("Helvetica", 18, "bold"),
        ).grid(row=0, column=0, columnspan=3, pady=(0, 16))

        tk.Label(container, text="Путь к базе данных:", bg=card_bg, fg=COSMIC_TEXT).grid(
            row=1, column=0, sticky="w"
        )
        self.path_var = tk.StringVar()
        ttk.Entry(container, textvariable=self.path_var, width=50, style="Cosmic.TEntry").grid(
            row=2, column=0, columnspan=2, sticky="ew", pady=(6, 10)
        )
        ttk.Button(container, text="Обзор", command=self._browse, style="Cosmic.TButton").grid(
            row=2, column=2, padx=(6, 0), sticky="ew"
        )

        tk.Label(container, text="Пароль:", bg=card_bg, fg=COSMIC_TEXT).grid(row=3, column=0, sticky="w")
        self.password_var = tk.StringVar()
        ttk.Entry(container, textvariable=self.password_var, show="*", style="Cosmic.TEntry").grid(
            row=4, column=0, columnspan=3, sticky="ew", pady=(6, 10)
        )

        self.force_reload_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            container, text="Принудительная перезагрузка БД",
            variable=self.force_reload_var, style="Cosmic.TCheckbutton",
        ).grid(row=5, column=0, columnspan=3, sticky="w", pady=(0, 12))

        self.connect_button = ttk.Button(
            container, text="Подключиться", style="Cosmic.TButton", command=self._connect
        )
        self.connect_button.grid(row=6, column=0, columnspan=3, sticky="ew")

        self.progress = ttk.Progressbar(
            container, mode="determinate", maximum=100, style="Cosmic.Horizontal.TProgressbar"
        )
        self.progress.grid(row=7, column=0, columnspan=3, sticky="ew", pady=(12, 0))
        self.progress.grid_remove()

        self.status_var = tk.StringVar(value="")
        tk.Label(container, textvariable=self.status_var, bg=card_bg, fg=COSMIC_MUTED).grid(
            row=8, column=0, columnspan=3, pady=(8, 0)
        )

        container.columnconfigure(0, weight=1)
        container.columnconfigure(1, weight=1)
        container.columnconfigure(2, weight=0)

        saved_path = self.app.config_manager.get_db_path()
        if saved_path:
            self.path_var.set(saved_path)

        self.init_starfield(self.canvas)

    # -- StarfieldMixin override -----------------------------------------------

    def on_starfield_resize(self, width: int, height: int) -> None:
        self._sf_canvas.coords(self.card_window, width / 2, height / 2)

    # -- Actions ---------------------------------------------------------------

    def _browse(self) -> None:
        path = filedialog.askopenfilename(
            title="Выберите SQLite базу данных",
            filetypes=[("SQLite DB", "*.db *.sqlite *.sqlite3"), ("Все файлы", "*.*")],
        )
        if path:
            self.path_var.set(path)

    def _connect(self) -> None:
        db_path = self.path_var.get().strip()
        password = self.password_var.get().strip()
        force_reload = self.force_reload_var.get()

        valid_passwords = Settings.get_access_passwords()
        if not valid_passwords or password not in valid_passwords:
            self.app.notify("Неверный пароль", level="error")
            return
        if not db_path:
            self.app.notify("Введите путь к базе данных", level="error")
            return

        self.connect_button.configure(state="disabled")
        self.progress["value"] = 0
        self.progress.grid()
        self.status_var.set("Подключение...")
        self.app.start_connect(db_path, password, force_reload)

    # -- Public helpers --------------------------------------------------------

    def update_progress(self, value: int, message: str) -> None:
        self.progress["value"] = max(0, min(100, value))
        self.status_var.set(message)

    def reset_ui(self) -> None:
        self.connect_button.configure(state="normal")
        self.progress.grid_remove()
        self.status_var.set("")

    def set_status(self, message: str) -> None:
        self.status_var.set(message)
