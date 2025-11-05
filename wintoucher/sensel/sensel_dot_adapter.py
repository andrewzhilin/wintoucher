"""Adapter to convert sensel touch events into application dots.

Usage:
    from wintoucher.controller.dots import Dots
    from wintoucher.sensel import sensel_touch_points as stp
    from wintoucher.sensel.sensel_dot_adapter import SenselDotAdapter

    dots = Dots()
    adapter = SenselDotAdapter(dots)
    adapter.start()

The adapter listens for pressed/released events from `sensel_touch_points` and
creates/removes `PressDot` instances in the provided `Dots` controller. By
default it maps sensel contact coordinates to a 1920x1080 screen; pass
screen_width/screen_height to change scaling.
"""
from typing import Dict, Optional

from wintoucher.controller.dots import Dots
from wintoucher.data.dot import Dot
import wintoucher.sensel.sensel_touch_points as stp


class SenselDotAdapter:
    def __init__(self, dots: Dots, screen_width: int = 1920, screen_height: int = 1080, dot_type: str = "Press"):
        self.dots = dots
        self.screen_width = screen_width
        self.screen_height = screen_height
        self.dot_type = dot_type
        # Map sensel contact id -> Dot instance
    self._map = {}  # type: Dict[int, Optional[Dot]]

    def start(self):
        stp.register_pressed_listener(self._on_pressed)
        stp.register_released_listener(self._on_released)

    def stop(self):
        stp.unregister_pressed_listener(self._on_pressed)
        stp.unregister_released_listener(self._on_released)
        # remove any remaining dots created by this adapter
        for dot in list(self._map.values()):
            try:
                self.dots.remove(dot)
            except Exception:
                pass
        self._map.clear()

    def _on_pressed(self, contact_id: int, x: float, y: float):
        """Create a dot for the pressed contact.

        x,y are expected to be in sensor coordinate space (0..1 or sensor width).
        By default we treat them as normalized [0..1] and scale to screen size.
        """
        try:
            sx = int(x * self.screen_width)
            sy = int(y * self.screen_height)
        except Exception:
            return

        # Create the dot; Dots.add sets last_operated_dot to the created dot
        try:
            self.dots.add(self.dot_type, sx, sy)
            new_dot = self.dots.last_operated_dot
            if new_dot is not None:
                self._map[contact_id] = new_dot
        except Exception:
            # best-effort, ignore failures
            pass

    def _on_released(self, contact_id: int):
        dot = self._map.get(contact_id)
        if not dot:
            return
        try:
            self.dots.remove(dot)
        except Exception:
            pass
        finally:
            self._map.pop(contact_id, None)
