"""
patterns.py — Built-in animation patterns for LEDGrid.

All patterns are blocking (they run loops). Call them, or use _step variants
for non-blocking integration with your own loop.
"""

import time
import random
from math import sin, cos, pi
from colors import wheel, fade_color, dim, random_color, RAINBOW, FIRE


# ── Helpers ────────────────────────────────────────────────────────────────

def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _safe_speed(speed):
    """Guard against speed=0 which causes ZeroDivisionError in duration-based loops."""
    return max(float(speed), 0.001)


# ── Patterns ────────────────────────────────────────────────────────────────

def pulse(grid, color=(0, 100, 255), speed=0.02, cycles=5):
    """
    Breathing fade: brightness oscillates 0→1→0.
    """
    speed = _safe_speed(speed)
    steps = max(1, int(cycles * 100))
    for i in range(steps):
        t = i / 100.0
        b = (sin(t * 2 * pi) + 1) / 2  # 0..1
        grid.fill(dim(color, b))
        grid.show()
        time.sleep(speed)


def rainbow_cycle(grid, speed=0.02, cycles=3):
    """
    Rotating rainbow across all pixels.
    """
    speed = _safe_speed(speed)
    steps = max(1, 256 * cycles)
    for offset in range(steps):
        for y in range(grid.height):
            for x in range(grid.width):
                idx = (x + y + offset) & 255
                grid.set_pixel(x, y, wheel(idx))
        grid.show()
        time.sleep(speed)


def scanner(grid, color=(255, 0, 0), tail=4, speed=0.05, rounds=3):
    """
    Larson scanner (Knight Rider) effect across rows.
    """
    speed = _safe_speed(speed)
    w = grid.width
    h = grid.height
    for _ in range(max(0, int(rounds))):
        # sweep right
        for cx in range(w):
            grid.clear()
            for y in range(h):
                for t in range(tail):
                    px = cx - t
                    if px >= 0:
                        f = 1.0 - (t / tail)
                        grid.set_pixel(px, y, dim(color, f))
            grid.show()
            time.sleep(speed)
        # sweep left
        for cx in range(w - 1, -1, -1):
            grid.clear()
            for y in range(h):
                for t in range(tail):
                    px = cx + t
                    if px < w:
                        f = 1.0 - (t / tail)
                        grid.set_pixel(px, y, dim(color, f))
            grid.show()
            time.sleep(speed)


def sparkle(grid, color=None, chance=0.05, fade=0.8, duration=5.0, speed=0.05):
    """
    Random sparkles with fade-down trail.
    Memory-safe: uses a single flat bytearray and integer math.
    """
    speed = _safe_speed(speed)
    n = grid.num_pixels
    if n == 0 or duration <= 0:
        return

    # Flat fade buffer (0-255 per channel). Integer fade factor for speed.
    fade_buf = bytearray(n * 3)
    fade_int = max(0, min(255, int(fade * 255)))
    steps = max(1, int(duration / speed))

    for _ in range(steps):
        # Fade all channels
        for i in range(n * 3):
            fade_buf[i] = (fade_buf[i] * fade_int) >> 8

        # Spawn new sparkles
        if random.random() < chance:
            x = random.randint(0, grid.width - 1) if grid.width > 0 else 0
            y = random.randint(0, grid.height - 1) if grid.height > 0 else 0
            idx = grid.pixel_map[y][x]
            c = color if color else random_color()
            base = idx * 3
            fade_buf[base] = min(255, fade_buf[base] + c[0])
            fade_buf[base + 1] = min(255, fade_buf[base + 1] + c[1])
            fade_buf[base + 2] = min(255, fade_buf[base + 2] + c[2])

        # Write to grid
        for i in range(n):
            base = i * 3
            if fade_buf[base] or fade_buf[base + 1] or fade_buf[base + 2]:
                grid.set_index(i, (fade_buf[base], fade_buf[base + 1], fade_buf[base + 2]))
            else:
                grid.set_index(i, (0, 0, 0))
        grid.show()
        time.sleep(speed)


def plasma(grid, speed=0.02, duration=10.0):
    """
    Sine-wave plasma field. Math-heavy but pretty.
    """
    speed = _safe_speed(speed)
    if grid.num_pixels == 0 or duration <= 0:
        return
    t = 0.0
    w = grid.width
    h = grid.height
    steps = max(1, int(duration / speed))
    for _ in range(steps):
        for y in range(h):
            for x in range(w):
                v = sin(x / 3.0 + t) + sin(y / 2.0 + t) + sin((x + y) / 4.0 + t)
                v = (v + 3) / 6  # normalize 0..1 roughly
                hue = int(v * 255) & 255
                grid.set_pixel(x, y, wheel(hue))
        grid.show()
        t += 0.1
        time.sleep(speed)


def text_scroll(grid, text, color=(255, 255, 255), speed=0.1):
    """
    Scroll text across the matrix horizontally.
    Assumes at least 5 rows height for the 3x5 font.
    """
    speed = _safe_speed(speed)
    text = str(text).upper()
    if not text or grid.height < 5:
        return
    pad = 1
    total_w = len(text) * (3 + pad)
    y = (grid.height - 5) // 2
    for offset in range(-grid.width, total_w + 1):
        grid.clear()
        for i, ch in enumerate(text):
            x = i * (3 + pad) - offset
            if -3 < x < grid.width:
                grid.text(ch, x, y, color)
        grid.show()
        time.sleep(speed)


def fire_effect(grid, cooling=50, sparking=80, speed=0.05, duration=10.0):
    """
    Doom-style fire effect. Needs tall grid (height >= 8) to look good.
    Memory-safe: uses a single flat bytearray for heat.
    """
    speed = _safe_speed(speed)
    h = grid.height
    w = grid.width
    if h == 0 or w == 0 or duration <= 0:
        return

    n = w * h
    heat = bytearray(n)
    steps = max(1, int(duration / speed))

    for _ in range(steps):
        # Cool down
        for i in range(n):
            cool = random.randint(0, ((cooling * 10) // h) + 2)
            val = heat[i] - cool
            heat[i] = val if val > 0 else 0

        # Rise (shift heat up, average neighbors)
        # Start from second-to-bottom row and move up
        for y in range(h - 1, 0, -1):
            row_base = y * w
            above_base = (y - 1) * w
            for x in range(w):
                idx = (x + random.randint(-1, 1)) % w
                val = heat[above_base + idx] - 1
                heat[row_base + x] = val if val > 0 else 0

        # Ignite bottom row
        for x in range(w):
            if random.randint(0, 255) < sparking:
                val = heat[x] + random.randint(100, 255)
                heat[x] = val if val < 255 else 255

        # Map heat to colors
        grid.clear()
        pal_len = len(FIRE)
        for y in range(h):
            for x in range(w):
                t = heat[y * w + x]
                pal_idx = min(pal_len - 1, int(t / 255 * (pal_len - 1)))
                grid.set_pixel(x, h - 1 - y, FIRE[pal_idx])
        grid.show()
        time.sleep(speed)


def comet(grid, color=(255, 0, 0), tail=6, speed=0.03, bounces=5):
    """
    A single comet bouncing around the perimeter.
    """
    speed = _safe_speed(speed)
    w, h = grid.width, grid.height
    if w == 0 or h == 0 or bounces <= 0:
        return

    x, y = w // 2, h // 2
    dx, dy = 1, 1
    tail_len = max(1, int(tail))
    # Ring buffer for trail: fixed size, no O(n) insert(0)
    trail = [(x, y)] * tail_len
    head = 0

    max_steps = bounces * (w + h) * 4
    for _ in range(max(1, max_steps)):
        head = (head + 1) % tail_len
        trail[head] = (x, y)

        grid.clear()
        for i in range(tail_len):
            idx = (head - i) % tail_len
            tx, ty = trail[idx]
            f = 1.0 - (i / tail_len)
            grid.set_pixel(tx, ty, dim(color, f))
        grid.show()
        time.sleep(speed)

        x += dx
        y += dy
        if x <= 0 or x >= w - 1:
            dx = -dx
        if y <= 0 or y >= h - 1:
            dy = -dy

        # Occasionally randomize direction
        if random.randint(0, 50) == 0:
            dx = random.choice([-1, 1])
            dy = random.choice([-1, 1])


# ── 1D strip patterns ─────────────────────────────────────────────────────────

def color_wipe(grid, color=(255, 255, 255), speed=0.02, direction='forward'):
    """
    Fill the strip one pixel at a time.
    direction: 'forward' (index 0→N) or 'backward' (N→0)
    """
    speed = _safe_speed(speed)
    n = grid.num_pixels
    if n == 0:
        return
    if direction == 'backward':
        for i in range(n - 1, -1, -1):
            grid.set_index(i, color)
            grid.show()
            time.sleep(speed)
    else:
        for i in range(n):
            grid.set_index(i, color)
            grid.show()
            time.sleep(speed)


def theater_chase(grid, color=(255, 255, 255), spacing=3, speed=0.1, cycles=5):
    """
    Theater-style crawling lights.
    """
    speed = _safe_speed(speed)
    n = grid.num_pixels
    if n == 0:
        return
    steps = max(1, int(cycles * spacing))
    for step in range(steps):
        grid.clear()
        for i in range(step, n, spacing):
            grid.set_index(i, color)
        grid.show()
        time.sleep(speed)


def running_lights(grid, color=(255, 0, 0), tail=5, speed=0.05, cycles=3):
    """
    A block of light running around the strip with a fading tail.
    """
    speed = _safe_speed(speed)
    n = grid.num_pixels
    if n == 0 or tail <= 0:
        return
    steps = max(1, int(cycles * n))
    for i in range(steps):
        grid.clear()
        pos = i % n
        for t in range(tail):
            idx = (pos - t) % n
            f = 1.0 - (t / tail)
            grid.set_index(idx, dim(color, f))
        grid.show()
        time.sleep(speed)
