"""Five-landmark New Year timeline display for LEDMatrix."""

from __future__ import annotations

import json
import random
import tempfile
import time
import uuid
from collections import deque
from datetime import datetime, timedelta, timezone
from math import ceil
from pathlib import Path
from typing import List, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont

from src.plugin_system.base_plugin import BasePlugin

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover - only for older Python runtimes
    ZoneInfo = None


CANVAS_SIZE = (256, 32)
SKY_COLOURS = {
    "Original": (0, 33, 75),
    "Darker": (0, 9, 21),
    "Lighter": (0, 43, 96),
    "Bright": (0, 55, 124),
}
LANDMARK_COUNT = 5
BLOCK_BOUNDARIES = (0, 51, 102, 154, 205, 256)
FIREWORK_FILENAMES = ("i1.gif", "i2.gif", "i3.gif", "i4.gif", "i5.gif")
FRAME_OFFSETS_MS = (0, 173, 346, 519, 692)
GREETING_TEXT = "HAPPY NEW YEAR, 2027"
COUNTDOWN_PLACEHOLDER = "00:00:00:00"
FIREWORK_ACTIVATION_UTC = (
    datetime(2027, 1, 1, 10, 0, tzinfo=timezone.utc),  # Hawaii, GMT-10
    datetime(2027, 1, 1, 5, 0, tzinfo=timezone.utc),   # New York, GMT-5
    datetime(2027, 1, 1, 0, 0, tzinfo=timezone.utc),   # London, GMT
    datetime(2026, 12, 31, 18, 30, tzinfo=timezone.utc),  # India, GMT+5:30
    datetime(2026, 12, 31, 13, 0, tzinfo=timezone.utc),   # Sydney, GMT+11
)
TEST_SEQUENCE = (4, 3, 2, 1, 0)  # Sydney to Hawaii, right to left
TEST_STAGE_SECONDS = 3
ROTATION_WINDOW_BEFORE = timedelta(minutes=10)
ROTATION_WINDOW_AFTER = timedelta(minutes=10)
ROTATION_RETRY_SECONDS = 30
TEST_MARKER_PATH = Path(tempfile.gettempdir()) / "ledmatrix-new-years-tracker-test.json"


class NewYearsTrackerPlugin(BasePlugin):
    """Composite the supplied background, five firework loops and mask."""

    # The firework GIFs advance at 10 FPS; the core otherwise samples displays
    # at 1 FPS, which would make the animation appear frozen or jumpy.
    needs_high_fps = True

    def __init__(self, plugin_id, config, display_manager, cache_manager, plugin_manager):
        super().__init__(plugin_id, config, display_manager, cache_manager, plugin_manager)
        self.firework_speed = self._read_speed(config or {})
        self._started_at = time.monotonic()
        self._timezone = self._load_timezone()
        self._new_year = datetime(2027, 1, 1, 0, 0, 0, tzinfo=self._timezone)
        self._display_text = COUNTDOWN_PLACEHOLDER
        self._active_fireworks = [False] * LANDMARK_COUNT
        self._test_marker_signature = None
        self._test_started_at = None
        self._test_run_id = None
        self._test_stage_seconds = TEST_STAGE_SECONDS
        self._rotation_window_end = None
        self._rotation_retry_at = 0.0
        self._rotation_request = getattr(self, "request_on_demand", None)
        self._rotation_cache_set = getattr(self.cache_manager, "set", None)
        if not callable(self._rotation_request) and not callable(self._rotation_cache_set):
            self.logger.warning(
                "Scheduled rotation pause is unavailable: no on-demand API "
                "or legacy display request mailbox"
            )
        self._asset_error = None
        self.background = None
        self.masked_foreground = None
        self.firework_animations: List[Tuple[List[Image.Image], List[int]]] = []
        self._load_assets()
        self.update()

    def _load_timezone(self):
        if ZoneInfo is not None:
            try:
                return ZoneInfo("Europe/London")
            except Exception as error:
                self.logger.warning("Europe/London timezone data unavailable: %s", error)
        return timezone.utc

    def get_update_interval(self):
        """Check scheduled plugin rotation takeovers once per second."""
        return 1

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
                frame = self._clear_border_matte(frame)
                frames.append(frame)
                delays.append(max(20, int(animation.info.get("duration", 100) or 100)))
        if not frames:
            raise ValueError(f"No frames found in {path.name}")
        return frames, delays

    @staticmethod
    def _clear_border_matte(frame: Image.Image) -> Image.Image:
        """Make a flat white GIF matte transparent while preserving white sparks.

        The generated firework GIFs have white, opaque canvases. Flood-filling
        only white pixels connected to the image border removes that matte but
        leaves isolated white highlights inside the bursts intact.
        """
        image = frame.convert("RGBA")
        width, height = image.size
        pixels = image.load()
        corner = pixels[0, 0]
        if corner[3] == 0:
            return image

        background = corner[:3]
        tolerance = 24

        def matches_background(x: int, y: int) -> bool:
            pixel = pixels[x, y]
            return pixel[3] > 0 and max(
                abs(pixel[channel] - background[channel]) for channel in range(3)
            ) <= tolerance

        queue = deque()
        seen = bytearray(width * height)

        def enqueue(x: int, y: int) -> None:
            index = y * width + x
            if not seen[index]:
                seen[index] = 1
                queue.append((x, y))

        for x in range(width):
            enqueue(x, 0)
            enqueue(x, height - 1)
        for y in range(1, height - 1):
            enqueue(0, y)
            enqueue(width - 1, y)

        while queue:
            x, y = queue.popleft()
            if not matches_background(x, y):
                continue
            red, green, blue, _ = pixels[x, y]
            pixels[x, y] = (red, green, blue, 0)
            if x > 0:
                enqueue(x - 1, y)
            if x + 1 < width:
                enqueue(x + 1, y)
            if y > 0:
                enqueue(x, y - 1)
            if y + 1 < height:
                enqueue(x, y + 1)
        return image

    def _load_assets(self) -> None:
        try:
            self.background = self._open_canvas_asset(
                "background.webp", Image.Resampling.NEAREST
            )
            mask = self._open_canvas_asset(
                "background-mask.webp", Image.Resampling.NEAREST
            ).convert("L")
            # Keep the original WebP colours unless a sky override is selected.
            self._sky_mask = Image.new("L", self.background.size)
            pixels = self.background.load()
            for y in range(self.background.height):
                for x in range(self.background.width):
                    r, g, b, alpha = pixels[x, y]
                    if mask.getpixel((x, y)) < 16 and r <= 5 and abs(g - 33) <= 4 and abs(b - 75) <= 6:
                        self._sky_mask.putpixel((x, y), 255)

            # Scatter fixed single-pixel stars once, leaving space around each one.
            rng = random.Random(2027)
            stars = []
            colours = ((45, 78, 123, 255), (70, 105, 150, 255), (110, 143, 185, 255))

            def scatter(rows, count, spacing):
                candidates = [(x, y) for y in rows for x in range(1, CANVAS_SIZE[0] - 1)
                              if self._sky_mask.getpixel((x, y))]
                rng.shuffle(candidates)
                for x, y in candidates:
                    if any((x - sx)**2 + (y - sy)**2 < spacing**2 for sx, sy in stars):
                        continue
                    stars.append((x, y))
                    pixels[x, y] = rng.choice(colours)
                    self._sky_mask.putpixel((x, y), 0)
                    count -= 1
                    if not count:
                        break

            scatter(range(1, 23), 48, 5)
            scatter(range(17, 30), 24, 4)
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
        now_utc = datetime.now(timezone.utc)
        self._refresh_countdown(now_utc)
        self._active_fireworks = [
            now_utc >= activation for activation in FIREWORK_ACTIVATION_UTC
        ]
        self._apply_test_sequence(time.monotonic())
        canvas = self.background.copy()
        shade = self.config.get("sky_colour", "Original")
        if shade in SKY_COLOURS and shade != "Original":
            canvas.paste((*SKY_COLOURS[shade], 255), (0, 0), self._sky_mask)

        for index, animation in enumerate(self.firework_animations):
            if not self._active_fireworks[index]:
                continue
            block_left = BLOCK_BOUNDARIES[index]
            block_right = BLOCK_BOUNDARIES[index + 1]
            firework = self._frame_at(animation, elapsed_ms, FRAME_OFFSETS_MS[index])
            x = block_left + (block_right - block_left - firework.width) // 2
            canvas.alpha_composite(firework, (x, 0))

        # The mask is white over the landmarks and black over the sky, so this
        # restores the original landmark pixels above the fireworks.
        canvas.alpha_composite(self.masked_foreground)

        # Match the Christmas Tracker's centered warm-white text and shadow.
        draw = ImageDraw.Draw(canvas, "RGBA")
        line = self._display_text
        font = getattr(self.display_manager, "small_font", None) or ImageFont.load_default()
        bounds = draw.textbbox((0, 0), line, font=font)
        text_width = bounds[2] - bounds[0]
        if text_width > CANVAS_SIZE[0] - 20:
            font = getattr(self.display_manager, "extra_small_font", None) or ImageFont.load_default()
            bounds = draw.textbbox((0, 0), line, font=font)
            text_width = bounds[2] - bounds[0]
        x = max(0, (CANVAS_SIZE[0] - text_width) // 2 - bounds[0])
        y = 1 - bounds[1]
        draw.text((x + 1, y + 1), line, font=font, fill=(0, 0, 0, 220))
        draw.text((x, y), line, font=font, fill=(255, 249, 229, 255))
        return canvas

    def update(self):
        """Check whether a landmark window should take over plugin rotation."""
        now_utc = datetime.now(timezone.utc)
        self._manage_rotation_window(now_utc)

    def _refresh_countdown(self, now_utc):
        """Render countdown digits from the current clock, without timer drift."""
        now = now_utc.astimezone(self._timezone)
        remaining = (self._new_year - now).total_seconds()
        if remaining <= 0:
            self._display_text = GREETING_TEXT
            return

        day_seconds = 24 * 60 * 60
        if remaining >= day_seconds:
            # Count complete 24-hour periods, rather than rounding a partial
            # day up (which made 17 days plus a few hours display as 18).
            days_left = int(remaining // day_seconds)
            unit = "DAY" if days_left == 1 else "DAYS"
            self._display_text = f"{days_left} {unit} TILL NEW YEAR"
            return

        # Show hours/minutes/seconds for the final day. Clamp the rounded
        # value so a just-under-24-hour countdown starts at 23:59:59.
        seconds_left = min(day_seconds - 1, max(1, ceil(remaining)))
        hours, remainder = divmod(seconds_left, 60 * 60)
        minutes, seconds = divmod(remainder, 60)
        self._display_text = f"{hours:02d}H:{minutes:02d}M:{seconds:02d}S TILL NEW YEAR"

    @staticmethod
    def _active_rotation_window_end(now_utc):
        """Return the end of any active ten-minutes-before/after window."""
        active_ends = [
            activation + ROTATION_WINDOW_AFTER
            for activation in FIREWORK_ACTIVATION_UTC
            if activation - ROTATION_WINDOW_BEFORE <= now_utc
            < activation + ROTATION_WINDOW_AFTER
        ]
        return max(active_ends) if active_ends else None

    def _manage_rotation_window(self, now_utc):
        """Pin this plugin during each landmark's 20-minute New Year window."""
        window_end = self._active_rotation_window_end(now_utc)
        if window_end is None:
            self._rotation_window_end = None
            return
        if self._rotation_window_end == window_end:
            return
        if not callable(self._rotation_request) and not callable(self._rotation_cache_set):
            return

        now_monotonic = time.monotonic()
        if now_monotonic < self._rotation_retry_at:
            return

        duration = max(1.0, (window_end - now_utc).total_seconds())
        try:
            if callable(self._rotation_request):
                request_id = self._rotation_request(
                    mode="new_years_tracker",
                    duration=duration,
                    pinned=True,
                )
            else:
                request_id = str(uuid.uuid4())
                self._rotation_cache_set("display_on_demand_request", {
                    "request_id": request_id,
                    "action": "start",
                    "plugin_id": self.plugin_id,
                    "mode": "new_years_tracker",
                    "duration": duration,
                    "pinned": True,
                    "timestamp": time.time(),
                })
        except Exception as error:
            self.logger.warning("Could not pause rotation for New Year window: %s", error)
            self._rotation_retry_at = now_monotonic + ROTATION_RETRY_SECONDS
            return

        if request_id is None:
            self.logger.debug("Rotation pause request was not accepted; will retry")
            self._rotation_retry_at = now_monotonic + ROTATION_RETRY_SECONDS
            return

        self._rotation_window_end = window_end
        self.logger.info(
            "Paused plugin rotation for New Year window until %s UTC",
            window_end.isoformat(),
        )

    def _apply_test_sequence(self, now_monotonic):
        """Show one test panel at a time, using the display frame clock.

        The action writes a marker atomically. Its file timestamp is checked
        on each rendered frame, while the JSON is read only for a new test.
        This keeps the preview in sync with the animation refresh rather than
        the one-second countdown update interval.
        """
        try:
            stat = TEST_MARKER_PATH.stat()
            signature = (stat.st_mtime_ns, stat.st_size)
        except OSError:
            self._test_marker_signature = None
            self._test_started_at = None
            self._test_run_id = None
            return

        if signature != self._test_marker_signature:
            try:
                with TEST_MARKER_PATH.open("r", encoding="utf-8") as marker_file:
                    marker = json.load(marker_file)
                started_at = float(marker["started_at_monotonic"])
                run_id = str(marker["run_id"])
                stage_seconds = float(marker.get("stage_seconds", TEST_STAGE_SECONDS))
                if stage_seconds <= 0:
                    raise ValueError("stage_seconds must be positive")
            except (OSError, ValueError, TypeError, KeyError):
                self._test_marker_signature = signature
                self._test_started_at = None
                self._test_run_id = None
                return

            self._test_marker_signature = signature
            self._test_started_at = started_at
            self._test_run_id = run_id
            self._test_stage_seconds = stage_seconds

        if self._test_started_at is None:
            return
        elapsed = now_monotonic - self._test_started_at
        total_duration = self._test_stage_seconds * len(TEST_SEQUENCE)
        if elapsed < 0 or elapsed >= total_duration:
            return

        stage = min(len(TEST_SEQUENCE) - 1, int(elapsed // self._test_stage_seconds))
        self._active_fireworks = [False] * LANDMARK_COUNT
        self._active_fireworks[TEST_SEQUENCE[stage]] = True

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

        if self.config.get("solid_sky_diagnostic", False):
            shade = self.config.get("sky_colour", "Original")
            sample = Image.new("RGB", target.size, SKY_COLOURS.get(shade, SKY_COLOURS["Original"]))
            if shade == "Compare":
                count = len(SKY_COLOURS)
                for i, colour in enumerate(SKY_COLOURS.values()):
                    left = i * target.width // count
                    right = (i + 1) * target.width // count
                    sample.paste(colour, (left, 0, right, target.height))
            target.paste(sample.convert(target.mode))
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

