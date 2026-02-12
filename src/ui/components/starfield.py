"""Reusable starfield animation mixin for tkinter canvases (DRY principle)."""

import random
import tkinter as tk
from typing import Optional, List, Dict, Tuple, Any


class StarfieldMixin:
    """Mixin providing animated starfield background on a tk.Canvas.

    Call ``init_starfield(canvas)`` after the canvas is created.
    Override ``on_starfield_resize(width, height)`` for extra resize handling.
    """

    _sf_canvas: tk.Canvas
    _sf_stars: List[Dict[str, Any]]
    _sf_gradient_items: List[int]
    _sf_canvas_size: Tuple[int, int]
    _sf_config: Dict[str, Any]

    def init_starfield(
        self,
        canvas: tk.Canvas,
        *,
        star_density: int = 12000,
        min_stars: int = 80,
        max_stars: int = 180,
        speed_range: Tuple[float, float] = (0.15, 0.6),
        drift_range: Tuple[float, float] = (-0.15, 0.15),
        radius_range: Tuple[float, float] = (0.6, 1.6),
        animate_interval: int = 50,
        gradient_top: Tuple[int, int, int] = (5, 10, 20),
        gradient_bottom: Tuple[int, int, int] = (11, 24, 46),
        gradient_steps: int = 40,
        star_colors: Optional[List[str]] = None,
    ) -> None:
        self._sf_canvas = canvas
        self._sf_stars = []
        self._sf_gradient_items = []
        self._sf_canvas_size = (0, 0)
        self._sf_config = {
            "star_density": star_density,
            "min_stars": min_stars,
            "max_stars": max_stars,
            "speed_range": speed_range,
            "drift_range": drift_range,
            "radius_range": radius_range,
            "animate_interval": animate_interval,
            "gradient_top": gradient_top,
            "gradient_bottom": gradient_bottom,
            "gradient_steps": gradient_steps,
            "star_colors": star_colors or ["#ffffff", "#e2e8f0", "#c7d2fe", "#a5b4fc"],
        }
        canvas.bind("<Configure>", self._sf_on_canvas_resize)
        self._sf_animate()

    def on_starfield_resize(self, width: int, height: int) -> None:
        """Override in subclass for extra resize handling (e.g. reposition cards)."""

    def _sf_on_canvas_resize(self, event: tk.Event) -> None:
        width = max(1, event.width)
        height = max(1, event.height)
        if (width, height) != self._sf_canvas_size:
            self._sf_canvas_size = (width, height)
            self._sf_draw_gradient(width, height)
            self._sf_create_stars(width, height)
        self.on_starfield_resize(width, height)

    def _sf_draw_gradient(self, width: int, height: int) -> None:
        for item_id in self._sf_gradient_items:
            self._sf_canvas.delete(item_id)
        self._sf_gradient_items = []
        top = self._sf_config["gradient_top"]
        bottom = self._sf_config["gradient_bottom"]
        steps = self._sf_config["gradient_steps"]
        for i in range(steps):
            ratio = i / max(1, steps - 1)
            r = int(top[0] + (bottom[0] - top[0]) * ratio)
            g = int(top[1] + (bottom[1] - top[1]) * ratio)
            b = int(top[2] + (bottom[2] - top[2]) * ratio)
            color = f"#{r:02x}{g:02x}{b:02x}"
            y1 = int(height * (i / steps))
            y2 = int(height * ((i + 1) / steps))
            rect = self._sf_canvas.create_rectangle(
                0, y1, width, y2, outline="", fill=color
            )
            self._sf_gradient_items.append(rect)
        self._sf_canvas.lower("all")

    def _sf_create_stars(self, width: int, height: int) -> None:
        for star in self._sf_stars:
            self._sf_canvas.delete(star["item"])
        self._sf_stars = []
        cfg = self._sf_config
        count = max(
            cfg["min_stars"],
            min(cfg["max_stars"], int(width * height / cfg["star_density"])),
        )
        for _ in range(count):
            x = random.uniform(0, width)
            y = random.uniform(0, height)
            radius = random.uniform(*cfg["radius_range"])
            speed = random.uniform(*cfg["speed_range"])
            drift = random.uniform(*cfg["drift_range"])
            color = random.choice(cfg["star_colors"])
            item = self._sf_canvas.create_oval(
                x - radius, y - radius, x + radius, y + radius,
                fill=color, outline="",
            )
            self._sf_stars.append({
                "x": x, "y": y, "r": radius,
                "speed": speed, "drift": drift, "item": item,
            })

    def _sf_animate(self) -> None:
        try:
            if not self._sf_canvas.winfo_exists():
                return
        except Exception:
            return
        width, height = self._sf_canvas_size
        if width > 1 and height > 1:
            for star in self._sf_stars:
                star["y"] += star["speed"]
                star["x"] += star["drift"]
                if star["y"] > height + 2:
                    star["y"] = -2
                    star["x"] = random.uniform(0, width)
                if star["x"] < -5 or star["x"] > width + 5:
                    star["x"] = random.uniform(0, width)
                r = star["r"]
                self._sf_canvas.coords(
                    star["item"],
                    star["x"] - r, star["y"] - r,
                    star["x"] + r, star["y"] + r,
                )
        self._sf_canvas.after(self._sf_config["animate_interval"], self._sf_animate)
