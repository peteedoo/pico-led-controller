"""
ledgrid.py — 2D Layout Engine for WS2812B LEDs on Raspberry Pi Pico

Maps logical (x, y) coordinates to physical LED indices.
Supports multiple wiring layouts: linear, snake (zig-zag), custom maps.
Includes gamma correction and non-destructive brightness control.
"""

from machine import Pin
import array
import rp2

# ── PIO Assembly for WS2812B timing ──────────────────────────────────────────
# The SM runs at a fixed 8 MHz (independent of the RP2040 system clock).
# This gives ~1.25 µs per bit and works with WS2812B and compatible variants.
#
# Timing at 8 MHz (0.125 µs/cycle):
#   T0H = T1     = 2 cycles = 0.25 µs  (spec: 0.4 ± 0.15 µs, min = 0.25 µs)
#   T0L = T2+T3  = 8 cycles = 1.00 µs  (spec: 0.85 ± 0.15 µs, max = 1.00 µs)
#   T1H = T1+T2  = 7 cycles = 0.875 µs (spec: 0.8 ± 0.15 µs)
#   T1L = T3     = 3 cycles = 0.375 µs (spec: 0.45 ± 0.15 µs)
#
# T0H is exactly at the datasheet minimum. This is the canonical MicroPython
# timing and works with genuine WS2812B and most clones. If you have strips
# that flicker, try a 330–470 Ω resistor on the data line and ensure a
# solid common ground. Overclocking the RP2040 system clock does NOT affect
# this because the PIO divider is calculated from the set frequency (8 MHz).

@rp2.asm_pio(
    sideset_init=rp2.PIO.OUT_LOW,
    out_shiftdir=rp2.PIO.SHIFT_LEFT,
    autopull=True,
    pull_thresh=24,
)
def _ws2812():
    T1 = 2
    T2 = 5
    T3 = 3
    label("bitloop")
    out(x, 1)               .side(0)    [T3 - 1]
    jmp(not_x, "do_zero")   .side(1)    [T1 - 1]
    jmp("bitloop")          .side(1)    [T2 - 1]
    label("do_zero")
    nop()                   .side(0)    [T2 - 1]


# ── Minimal 3×5 font for digits and uppercase letters ────────────────────────

FONT_3x5 = {
    '0': [0b111, 0b101, 0b101, 0b101, 0b111],
    '1': [0b010, 0b010, 0b010, 0b010, 0b010],
    '2': [0b111, 0b001, 0b111, 0b100, 0b111],
    '3': [0b111, 0b001, 0b111, 0b001, 0b111],
    '4': [0b101, 0b101, 0b111, 0b001, 0b001],
    '5': [0b111, 0b100, 0b111, 0b001, 0b111],
    '6': [0b111, 0b100, 0b111, 0b101, 0b111],
    '7': [0b111, 0b001, 0b001, 0b001, 0b001],
    '8': [0b111, 0b101, 0b111, 0b101, 0b111],
    '9': [0b111, 0b101, 0b111, 0b001, 0b001],
    'A': [0b010, 0b101, 0b111, 0b101, 0b101],
    'B': [0b110, 0b101, 0b110, 0b101, 0b110],
    'C': [0b011, 0b100, 0b100, 0b100, 0b011],
    'D': [0b110, 0b101, 0b101, 0b101, 0b110],
    'E': [0b111, 0b100, 0b111, 0b100, 0b111],
    'F': [0b111, 0b100, 0b111, 0b100, 0b100],
}


class LEDGrid:
    """
    Grid of individually addressable WS2812B LEDs.

    Parameters
    ----------
    width : int
        Number of columns (x direction).
    height : int
        Number of rows (y direction).
    pin : int
        GPIO pin number for data line (e.g., 0 for GP0).
    layout : str or list
        'linear' — row-major, left-to-right, top-to-bottom.
        'snake'  — zig-zag rows (every other row reversed).
        'snake_col' — zig-zag columns.
        list     — custom 2D mapping: layout[y][x] = led_index.
    brightness : float
        Global brightness multiplier (0.0 - 1.0).
    sm_id : int
        PIO StateMachine ID (0-7). Default 0.
    gamma : float
        Gamma correction exponent (default 2.2). Use 1.0 to disable.
    """

    def __init__(self, width, height, pin=0, layout='snake', brightness=1.0, sm_id=0, gamma=2.2):
        self.width = max(0, int(width))
        self.height = max(0, int(height))
        self.num_pixels = self.width * self.height
        self.brightness = max(0.0, min(1.0, float(brightness)))

        # Build coordinate → LED index map
        if isinstance(layout, list):
            self._map = layout
        elif layout == 'linear':
            self._map = [[y * self.width + x for x in range(self.width)] for y in range(self.height)]
        elif layout == 'snake':
            self._map = []
            for y in range(self.height):
                row = [y * self.width + x for x in range(self.width)]
                if y % 2 == 1:
                    row.reverse()
                self._map.append(row)
        elif layout == 'snake_col':
            self._map = [[0] * self.width for _ in range(self.height)]
            for x in range(self.width):
                col = [y * self.width + x for y in range(self.height)]
                if x % 2 == 1:
                    col.reverse()
                for y, idx in enumerate(col):
                    self._map[y][x] = idx
        else:
            raise ValueError(f"Unknown layout: {layout}")

        # Logical RGB buffer (stores unmodified 0-255 values).
        # Flat layout: [R0, G0, B0, R1, G1, B1, ...]
        self._buffer = bytearray(self.num_pixels * 3)

        # Pre-allocated output array for show() to avoid GC churn.
        self._ar = array.array("I", [0] * self.num_pixels)

        # Gamma lookup table
        self._gamma = self._make_gamma(gamma)

        # PIO StateMachine at fixed 8 MHz
        self._sm = rp2.StateMachine(
            sm_id, _ws2812,
            freq=8_000_000,
            sideset_base=Pin(pin, Pin.OUT),
        )
        self._sm.active(1)

    # ── Internal helpers ────────────────────────────────────────────────────

    @staticmethod
    def _make_gamma(gamma):
        g = bytearray(256)
        # Clamp gamma to avoid division-by-zero-like behavior and extreme tables
        gamma = max(0.1, float(gamma))
        for i in range(256):
            g[i] = int(pow(i / 255.0, gamma) * 255.0 + 0.5)
        return g

    @staticmethod
    def _clamp_color(color):
        """Clamp a color tuple to 0-255 and return (r, g, b)."""
        if isinstance(color, (int, float)):
            v = max(0, min(255, int(color)))
            return (v, v, v)
        try:
            r, g, b = color
            return (max(0, min(255, int(r))),
                    max(0, min(255, int(g))),
                    max(0, min(255, int(b))))
        except Exception:
            return (0, 0, 0)

    @property
    def pixel_map(self):
        """Read-only access to the coordinate-to-index map."""
        return self._map

    def __len__(self):
        return self.num_pixels

    # ── 1D strip API ────────────────────────────────────────────────────────

    def set_index(self, idx, color):
        """Set pixel by flat index (0 .. num_pixels-1)."""
        if not (0 <= idx < self.num_pixels):
            return
        r, g, b = self._clamp_color(color)
        base = idx * 3
        self._buffer[base] = r
        self._buffer[base + 1] = g
        self._buffer[base + 2] = b

    def get_index(self, idx):
        """Get logical RGB color by flat index. Returns (0,0,0) if out of bounds."""
        if not (0 <= idx < self.num_pixels):
            return (0, 0, 0)
        base = idx * 3
        return (self._buffer[base], self._buffer[base + 1], self._buffer[base + 2])

    def set_range(self, start, end, color):
        """Fill a range of flat indices [start, end) with color."""
        r, g, b = self._clamp_color(color)
        start = max(0, min(self.num_pixels, int(start)))
        end = max(0, min(self.num_pixels, int(end)))
        buf = self._buffer
        for i in range(start, end):
            base = i * 3
            buf[base] = r
            buf[base + 1] = g
            buf[base + 2] = b

    def set_slice(self, start, colors):
        """Write a list/tuple of colors starting at flat index `start`."""
        start = max(0, min(self.num_pixels, int(start)))
        buf = self._buffer
        for offset, color in enumerate(colors):
            idx = start + offset
            if idx >= self.num_pixels:
                break
            r, g, b = self._clamp_color(color)
            base = idx * 3
            buf[base] = r
            buf[base + 1] = g
            buf[base + 2] = b

    # ── Core pixel operations ───────────────────────────────────────────────

    def set_pixel(self, x, y, color):
        """Set pixel at logical (x, y) to RGB tuple (0-255 each)."""
        if not (0 <= x < self.width and 0 <= y < self.height):
            return
        idx = self._map[y][x] * 3
        r, g, b = self._clamp_color(color)
        self._buffer[idx] = r
        self._buffer[idx + 1] = g
        self._buffer[idx + 2] = b

    def get_pixel(self, x, y):
        """Get logical RGB color at (x, y). Returns (0,0,0) if out of bounds."""
        if not (0 <= x < self.width and 0 <= y < self.height):
            return (0, 0, 0)
        idx = self._map[y][x] * 3
        return (self._buffer[idx], self._buffer[idx + 1], self._buffer[idx + 2])

    def fill(self, color):
        """Fill entire grid with one RGB color."""
        r, g, b = self._clamp_color(color)
        buf = self._buffer
        for i in range(self.num_pixels):
            base = i * 3
            buf[base] = r
            buf[base + 1] = g
            buf[base + 2] = b

    def clear(self):
        """Turn all pixels off."""
        buf = self._buffer
        for i in range(self.num_pixels * 3):
            buf[i] = 0

    def show(self):
        """Push buffer to physical LEDs. Must call after setting pixels."""
        buf = self._buffer
        ar = self._ar
        gamma = self._gamma
        bmul = self.brightness
        for i in range(self.num_pixels):
            base = i * 3
            r = int(gamma[buf[base]] * bmul)
            g = int(gamma[buf[base + 1]] * bmul)
            b = int(gamma[buf[base + 2]] * bmul)
            ar[i] = (g << 16) | (r << 8) | b
        self._sm.put(ar, 8)

    # ── Grid settings ───────────────────────────────────────────────────────

    def set_brightness(self, value):
        """Change global brightness (0.0-1.0). Applied on next show()."""
        self.brightness = max(0.0, min(1.0, float(value)))

    def set_gamma(self, gamma):
        """Update gamma correction table (e.g., 1.0 = off, 2.2 = standard)."""
        self._gamma = self._make_gamma(gamma)

    # ── Utility / higher-level drawing ──────────────────────────────────────

    def hline(self, y, color):
        """Draw horizontal line across row y."""
        for x in range(self.width):
            self.set_pixel(x, y, color)

    def vline(self, x, color):
        """Draw vertical line down column x."""
        for y in range(self.height):
            self.set_pixel(x, y, color)

    def rect(self, x, y, w, h, color, fill=False):
        """Draw rectangle at (x, y) with size (w, h)."""
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.width, x + w)
        y1 = min(self.height, y + h)
        for dy in range(y0, y1):
            for dx in range(x0, x1):
                if fill or dy == y0 or dy == y1 - 1 or dx == x0 or dx == x1 - 1:
                    self.set_pixel(dx, dy, color)

    def circle(self, cx, cy, radius, color):
        """Draw filled circle."""
        if radius <= 0:
            return
        r2 = radius * radius
        y_min = max(0, cy - radius)
        y_max = min(self.height - 1, cy + radius)
        for y in range(y_min, y_max + 1):
            dy = y - cy
            dx_max = int((r2 - dy * dy) ** 0.5)
            x_min = max(0, cx - dx_max)
            x_max = min(self.width - 1, cx + dx_max)
            for x in range(x_min, x_max + 1):
                self.set_pixel(x, y, color)

    def text(self, char, x, y, color, font=None):
        """Draw a single 3x5 character (simple built-in font)."""
        bmp = (font or FONT_3x5).get(str(char).upper())
        if not bmp:
            return
        for row, bits in enumerate(bmp):
            for col in range(3):
                if bits & (1 << (2 - col)):
                    self.set_pixel(x + col, y + row, color)

    def shift(self, direction, steps=1, wrap=False, fill_color=(0, 0, 0)):
        """
        Shift all pixels in a direction.
        direction: 'up', 'down', 'left', 'right'
        """
        if self.num_pixels == 0 or steps == 0:
            return
        steps = abs(int(steps))
        w, h = self.width, self.height
        buf = bytearray(self._buffer)  # copy

        if direction == 'right':
            for y in range(h):
                for x in range(w):
                    sx = x - steps
                    if wrap:
                        sx = sx % w
                    if 0 <= sx < w:
                        src = self._map[y][sx] * 3
                        dst = self._map[y][x] * 3
                        self._buffer[dst] = buf[src]
                        self._buffer[dst + 1] = buf[src + 1]
                        self._buffer[dst + 2] = buf[src + 2]
                    else:
                        self.set_pixel(x, y, fill_color)
        elif direction == 'left':
            for y in range(h):
                for x in range(w):
                    sx = x + steps
                    if wrap:
                        sx = sx % w
                    if 0 <= sx < w:
                        src = self._map[y][sx] * 3
                        dst = self._map[y][x] * 3
                        self._buffer[dst] = buf[src]
                        self._buffer[dst + 1] = buf[src + 1]
                        self._buffer[dst + 2] = buf[src + 2]
                    else:
                        self.set_pixel(x, y, fill_color)
        elif direction == 'down':
            for x in range(w):
                for y in range(h):
                    sy = y - steps
                    if wrap:
                        sy = sy % h
                    if 0 <= sy < h:
                        src = self._map[sy][x] * 3
                        dst = self._map[y][x] * 3
                        self._buffer[dst] = buf[src]
                        self._buffer[dst + 1] = buf[src + 1]
                        self._buffer[dst + 2] = buf[src + 2]
                    else:
                        self.set_pixel(x, y, fill_color)
        elif direction == 'up':
            for x in range(w):
                for y in range(h):
                    sy = y + steps
                    if wrap:
                        sy = sy % h
                    if 0 <= sy < h:
                        src = self._map[sy][x] * 3
                        dst = self._map[y][x] * 3
                        self._buffer[dst] = buf[src]
                        self._buffer[dst + 1] = buf[src + 1]
                        self._buffer[dst + 2] = buf[src + 2]
                    else:
                        self.set_pixel(x, y, fill_color)

    def rotate(self, steps=1):
        """Rotate the flat buffer by `steps` positions (positive = toward higher index)."""
        if self.num_pixels == 0:
            return
        steps = int(steps) % self.num_pixels
        if steps == 0:
            return
        # Simple approach: copy to temp, rotate, copy back
        buf = self._buffer
        tmp = bytearray(buf)
        pixel_bytes = self.num_pixels * 3
        byte_shift = steps * 3
        for i in range(pixel_bytes):
            buf[(i + byte_shift) % pixel_bytes] = tmp[i]

    def blend(self, other, alpha=0.5):
        """
        Blend another LEDGrid or a flat list of colors into this grid.
        `alpha` is the weight of `other` (0.0 = keep current, 1.0 = full other).
        """
        alpha = max(0.0, min(1.0, float(alpha)))
        if isinstance(other, LEDGrid):
            other_buf = other._buffer
        else:
            # Assume iterable of (r, g, b) or ints
            other_buf = bytearray(self.num_pixels * 3)
            for i, c in enumerate(other):
                if i >= self.num_pixels:
                    break
                r, g, b = self._clamp_color(c)
                base = i * 3
                other_buf[base] = r
                other_buf[base + 1] = g
                other_buf[base + 2] = b
        inv_a = 1.0 - alpha
        buf = self._buffer
        n = min(len(buf), len(other_buf))
        for i in range(n):
            buf[i] = int(buf[i] * inv_a + other_buf[i] * alpha)

    def copy(self):
        """Return a copy of the logical buffer as a flat bytearray."""
        return bytearray(self._buffer)

    def load_buffer(self, data):
        """Load a flat bytearray of RGB values into the logical buffer."""
        n = min(len(self._buffer), len(data))
        self._buffer[:n] = data[:n]

    # ── Context manager ───────────────────────────────────────────────────────

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.deinit()

    # ── Cleanup ─────────────────────────────────────────────────────────────

    def deinit(self):
        """Release PIO state machine and turn off LEDs."""
        self.clear()
        self.show()
        self._sm.active(0)
