"""UI theme constants and style configuration (Single Responsibility)."""

import tkinter as tk
from tkinter import ttk

# Cosmic theme color palette
COSMIC_BG = "#0b1120"
COSMIC_PANEL = "#0f172a"
COSMIC_SURFACE = "#111827"
COSMIC_TEXT = "#e2e8f0"
COSMIC_MUTED = "#94a3b8"
COSMIC_BORDER = "#1e293b"
COSMIC_ACCENT = "#3b82f6"
COSMIC_ACCENT_DARK = "#2563eb"


def setup_styles(root: tk.Tk) -> None:
    """Configure all ttk styles for the cosmic theme."""
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure("TFrame", background=COSMIC_BG)
    style.configure("TLabel", background=COSMIC_BG, foreground=COSMIC_TEXT)
    style.configure(
        "TButton", padding=8, background=COSMIC_SURFACE, foreground=COSMIC_TEXT
    )
    style.map(
        "TButton",
        background=[("active", COSMIC_BORDER), ("disabled", COSMIC_SURFACE)],
        foreground=[("disabled", COSMIC_MUTED)],
    )
    style.configure(
        "Accent.TButton",
        foreground=COSMIC_TEXT,
        background=COSMIC_ACCENT,
        padding=8,
    )
    style.map("Accent.TButton", background=[("active", COSMIC_ACCENT_DARK)])
    style.configure(
        "Danger.TButton", foreground="#ffffff", background="#c53030", padding=8
    )
    style.map("Danger.TButton", background=[("active", "#9b2c2c")])

    style.configure("Cosmic.TFrame", background=COSMIC_BG)
    style.configure("Cosmic.Panel.TFrame", background=COSMIC_PANEL)
    style.configure("Cosmic.Card.TFrame", background=COSMIC_SURFACE)
    style.configure("Cosmic.Toolbar.TFrame", background=COSMIC_PANEL)

    style.configure(
        "Header.TLabel",
        background=COSMIC_BG,
        foreground=COSMIC_TEXT,
        font=("Helvetica", 14, "bold"),
    )
    style.configure(
        "Section.TLabel",
        background=COSMIC_BG,
        foreground=COSMIC_TEXT,
        font=("Helvetica", 11, "bold"),
    )
    style.configure(
        "Cosmic.Header.TLabel",
        background=COSMIC_PANEL,
        foreground=COSMIC_TEXT,
        font=("Helvetica", 18, "bold"),
    )
    style.configure(
        "Cosmic.Card.Header.TLabel",
        background=COSMIC_SURFACE,
        foreground=COSMIC_TEXT,
        font=("Helvetica", 18, "bold"),
    )
    style.configure(
        "Cosmic.Section.TLabel",
        background=COSMIC_BG,
        foreground=COSMIC_TEXT,
        font=("Helvetica", 11, "bold"),
    )
    style.configure(
        "Cosmic.Panel.TLabel",
        background=COSMIC_PANEL,
        foreground=COSMIC_TEXT,
    )
    style.configure(
        "Cosmic.Muted.TLabel",
        background=COSMIC_BG,
        foreground=COSMIC_MUTED,
    )
    style.configure(
        "Cosmic.Card.Muted.TLabel",
        background=COSMIC_SURFACE,
        foreground=COSMIC_MUTED,
    )
    style.configure("Cosmic.Modal.TFrame", background=COSMIC_BG)
    style.configure(
        "Cosmic.Modal.Header.TLabel",
        background=COSMIC_BG,
        foreground=COSMIC_TEXT,
        font=("Helvetica", 16, "bold"),
    )
    style.configure(
        "Cosmic.Modal.Subtitle.TLabel",
        background=COSMIC_BG,
        foreground=COSMIC_MUTED,
    )
    style.configure(
        "Cosmic.TEntry",
        fieldbackground=COSMIC_PANEL,
        background=COSMIC_PANEL,
        foreground=COSMIC_TEXT,
        insertcolor=COSMIC_TEXT,
        padding=8,
    )
    style.configure(
        "Cosmic.TButton",
        foreground=COSMIC_TEXT,
        background=COSMIC_ACCENT,
        padding=8,
    )
    style.map(
        "Cosmic.TButton",
        background=[("active", COSMIC_ACCENT_DARK), ("disabled", COSMIC_SURFACE)],
        foreground=[("disabled", COSMIC_MUTED)],
    )
    style.configure(
        "Cosmic.TCheckbutton",
        foreground=COSMIC_TEXT,
        background=COSMIC_PANEL,
    )
    style.map(
        "Cosmic.TCheckbutton",
        background=[("active", COSMIC_PANEL), ("selected", COSMIC_PANEL)],
    )
    style.configure("TCheckbutton", background=COSMIC_BG, foreground=COSMIC_TEXT)
    style.map(
        "TCheckbutton",
        background=[("active", COSMIC_BG), ("selected", COSMIC_BG)],
    )
    style.configure(
        "Cosmic.Horizontal.TProgressbar",
        troughcolor=COSMIC_BORDER,
        bordercolor=COSMIC_BORDER,
        background=COSMIC_ACCENT,
    )
    style.configure(
        "Cosmic.Vertical.TScrollbar",
        troughcolor=COSMIC_PANEL,
        background=COSMIC_ACCENT,
        bordercolor=COSMIC_BORDER,
        lightcolor=COSMIC_BORDER,
        darkcolor=COSMIC_BORDER,
    )
    style.map(
        "Cosmic.Vertical.TScrollbar",
        background=[("active", COSMIC_ACCENT_DARK)],
        troughcolor=[("active", COSMIC_PANEL)],
    )
    style.configure(
        "Cosmic.Horizontal.TScrollbar",
        troughcolor=COSMIC_PANEL,
        background=COSMIC_ACCENT,
        bordercolor=COSMIC_BORDER,
        lightcolor=COSMIC_BORDER,
        darkcolor=COSMIC_BORDER,
    )
    style.map(
        "Cosmic.Horizontal.TScrollbar",
        background=[("active", COSMIC_ACCENT_DARK)],
        troughcolor=[("active", COSMIC_PANEL)],
    )
    style.configure("Cosmic.TPanedwindow", background=COSMIC_BG)
