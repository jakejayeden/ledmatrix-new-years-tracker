"""Five-landmark New Year timeline display for LEDMatrix."""

from __future__ import annotations

import time
from pathlib import Path
from typing import List, Sequence, Tuple

from PIL import Image, ImageDraw

from src.plugin_system.base_plugin import BasePlugin


CANVAS_SIZE = (256, 32)
LANDMARK_COUNT = 5
FIREWORK_FILENAMES = ("i1.gif", "i2.gif", "i3.gif", "i4.gif", "i5.gif")
FRAME_OFFSETS_MS = (0, 173, 346, 519, 692)


class NewYearsTrackerPlugin(BasePlugin):
    """Composite the supplied background, five firework loops and mask."""

    # The firework GIFs advance at 10 FPS; the core otherwise samples displays
    # at 1 FPS, which would make the animation appear frozen or jumpy.
    needs_high_fps = True

    def __init__(self, plugin_id, config, display_manager, cache_manager, plugin_manager):
        super().__init__(plugin_id, config, display_manager, cache_manager, plugin_manager)
        self.firework_speed = self._read_speed(config or {})
        self._started_at = time.monotonic()
        self._asset_error = None
        self.background = None
        self.masked_foreground = None
        self.firework_animations: List[Tuple[List[Image.Image], List[int]]] = []
        self._load_assets()

    @staticmethod
    def _read_speed(config):
        try:
            return min(2.0, max(0.25, float(config.get("firework_speed", 1.0))))
        except (TypeError, ValueError):
            return 1.0

    @property
    def assets_dir(self) -> Path:
        return Path(__file__).resolve().parent / "assets"

    def _open_canvas_asset(self, filename: str, resample) -> Image.Image:
        path = self.assets_dir / filename
        with Image.open(path) as source:
            image = source.convert("RGBA")
        if image.size != CANVAS_SIZE:
            self.logger.warning(
                "%s is %s; resizing it to the 256x32 tracker canvas",
                filename,
                image.size,
            )
            image = image.resize(CANVAS_SIZE, resample)
        return image

    def _load_gif(self, path: Path) -> Tuple[List[Image.Image], List[int]]:
        frames: List[Image.Image] = []
        delays: List[int] = []
        with Image.open(path) as animation:
            for frame_number in range(getattr(animation, "n_frames", 1)):
                animation.seek(frame_number)
                frame = animation.convert("RGBA").copy()
                if frame.size != (50, 32):
                    frame = frame.resize((50, 32), Image.Resampling.NEAREST)
                frames.append(frame)
                delays.append(max(20, int(animation.info.get("duration", 100) or 100)))
        if not frames:
            raise ValueError(f"No frames found in {path.name}")
        return frames, delays

    def _load_assets(self) -> None:
        try:
            self.background = self._open_canvas_asset(
                "background.webp", Image.Resampling.NEAREST
            )
            mask = self._open_canvas_asset(
                "background-mask.webp", Image.Resampling.NEAREST
            ).convert("L")
            self.masked_foreground = self.background.copy()
            self.masked_foreground.putalpha(mask)

            self.firework_animations = [
                self._load_gif(self.assets_dir / "fireworks" / filename)
                for filename in FIREWORK_FILENAMES
            ]
        except (OSError, ValueError) as error:
            self._asset_error = str(error)
            self.logger.error("New Year's Tracker assets could not be loaded: %s", error)

    @staticmethod
    def _frame_at(animation, elapsed_ms: float, offset_ms: int) -> Image.Image:
        frames, delays = animation
        total_ms = sum(delays)
        position = (elapsed_ms + offset_ms) % total_ms
        for frame, delay in zip(frames, delays):
            if position < delay:
                return frame
            position -= delay
        return frames[-1]

    def _compose_frame(self) -> Image.Image:
        elapsed_ms = (time.monotonic() - self._started_at) * 1000 * self.firework_speed
        canvas = self.background.copy()

        for index, animation in enumerate(self.firework_animations):
            block_left = index * CANVAS_SIZE[0] // LANDMARK_COUNT
            block_right = (index + 1) * CANVAS_SIZE[0] // LANDMARK_COUNT
            block_center = (block_left + block_right) / 2
            firework = self._frame_at(animation, elapsed_ms, FRAME_OFFSETS_MS[index])
            x = round(block_center - firework.width / 2)
            x = max(0, min(CANVAS_SIZE[0] - firework.width, x))
            canvas.alpha_composite(firework, (x, 0))

        # The mask is white over the landmarks and black over the sky, so this
        # restores the original landmark pixels above the fireworks.
        canvas.alpha_composite(self.masked_foreground)
        return canvas

    def update(self):
        """No network data is needed; animation timing is local."""
        return None

    def display(self, force_clear=False):
        target = self.display_manager.image
        if target is None:
            return

        if self._asset_error or self.background is None or len(self.firework_animations) != LANDMARK_COUNT:
            if force_clear:
                self.display_manager.clear()
            draw = ImageDraw.Draw(target)
            draw.rectangle(
                (0, 0, max(0, target.width - 1), max(0, target.height - 1)),
                fill=(0, 0, 0),
            )
            draw.text((2, max(0, target.height // 2 - 4)), "ASSETS?", fill=(255, 90, 60))
            self.display_manager.update_display()
            return

        frame = self._compose_frame()
        width = int(getattr(self.display_manager, "width", CANVAS_SIZE[0]))
        height = int(getattr(self.display_manager, "height", CANVAS_SIZE[1]))
        if frame.size != (width, height):
            frame = frame.resize((width, height), Image.Resampling.NEAREST)
        target.paste(frame.convert(target.mode), (0, 0))
        self.display_manager.update_display()

    def get_info(self):
        info = super().get_info()
        info["asset_status"] = "missing" if self._asset_error else "ready"
        info["landmark_blocks"] = LANDMARK_COUNT
        info["canvas_size"] = "256x32"
        return info

    def cleanup(self):
        for frames, _ in self.firework_animations:
            for frame in frames:
                frame.close()
        if self.background is not None:
            self.background.close()
        if self.masked_foreground is not None:
            self.masked_foreground.close()
        super().cleanup()

