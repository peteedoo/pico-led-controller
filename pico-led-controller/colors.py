"""
colors.py — Color utilities and named palettes for LED patterns.
"""

import random

# ── Named colors (RGB tuples, 0-255) ───────────────────────────────────────

BLACK       = (0, 0, 0)
WHITE       = (255, 255, 255)
RED         = (255, 0, 0)
GREEN       = (0, 255, 0)
BLUE        = (0, 0, 255)
YELLOW      = (255, 255, 0)
CYAN        = (0, 255, 255)
MAGENTA     = (255, 0, 255)
ORANGE      = (255, 165, 0)
PURPLE      = (128, 0, 128)
PINK        = (255, 192, 203)
LIME        = (50, 205, 50)
TEAL        = (0, 128, 128)
WARM_WHITE  = (255, 200, 100)
COOL_WHITE  = (200, 220, 255)

# ── Palettes (lists of colors) ─────────────────────────────────────────────

RAINBOW = [
    RED, ORANGE, YELLOW, LIME, GREEN, CYAN, BLUE, PURPLE, MAGENTA, PINK,
]

FIRE = [
    (0, 0, 0), (20, 0, 0), (50, 0, 0), (80, 10, 0),
    (120, 20, 0), (160, 40, 0), (200, 60, 0), (255, 80, 0),
    (255, 120, 0), (255, 160, 0), (255, 200, 0), (255, 255, 50),
]

ICE = [
    (0, 0, 20), (0, 10, 50), (0, 30, 80), (0, 50, 120),
    (0, 80, 160), (0, 120, 200), (50, 180, 255), (100, 220, 255),
]

# ── Gamma correction table (γ = 2.2) ──────────────────────────────────────

GAMMA8 = bytearray(256)
for _i in range(256):
    GAMMA8[_i] = int(pow(_i / 255.0, 2.2) * 255.0 + 0.5)

# ── Functions ──────────────────────────────────────────────────────────────

def wheel(pos):
    """
    Input 0-255, output RGB tuple cycling through rainbow.
    Useful for smooth color transitions.
    """
    pos = int(pos) & 255
    if pos < 85:
        return (255 - pos * 3, pos * 3, 0)
    if pos < 170:
        pos -= 85
        return (0, 255 - pos * 3, pos * 3)
    pos -= 170
    return (pos * 3, 0, 255 - pos * 3)


def fade_color(c1, c2, t):
    """
    Linear interpolation between two RGB colors.
    t: 0.0 = c1, 1.0 = c2
    """
    t = max(0.0, min(1.0, float(t)))
    r = int(c1[0] + (c2[0] - c1[0]) * t)
    g = int(c1[1] + (c2[1] - c1[1]) * t)
    b = int(c1[2] + (c2[2] - c1[2]) * t)
    return (r, g, b)


def dim(color, factor):
    """Dim a color by factor (0.0-1.0)."""
    f = max(0.0, min(1.0, float(factor)))
    return (int(color[0] * f), int(color[1] * f), int(color[2] * f))


def random_color():
    """Return a random RGB color."""
    return (random.randint(0, 255), random.randint(0, 255), random.randint(0, 255))


def hex_to_rgb(hexstr):
    """Convert '#RRGGBB' or 'RRGGBB' to (R, G, B)."""
    h = hexstr.lstrip('#')
    if len(h) != 6:
        raise ValueError(f"Invalid hex color: {hexstr}")
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))


def rgb_to_hex(color):
    """Convert (R, G, B) to '#RRGGBB'."""
    r = max(0, min(255, int(color[0])))
    g = max(0, min(255, int(color[1])))
    b = max(0, min(255, int(color[2])))
    return '#{:02x}{:02x}{:02x}'.format(r, g, b)


def hsv_to_rgb(h, s, v):
    """
    HSV to RGB conversion.
    h: 0-255 (hue), s: 0-255 (saturation), v: 0-255 (value)
    Returns (r, g, b) tuple 0-255.
    """
    s = max(0, min(255, int(s)))
    v = max(0, min(255, int(v)))
    if s == 0:
        return (v, v, v)
    h = int(h) % 256
    region = h // 43
    remainder = (h - (region * 43)) * 6
    p = (v * (255 - s)) >> 8
    q = (v * (255 - ((s * remainder) >> 8))) >> 8
    t = (v * (255 - ((s * (255 - remainder)) >> 8))) >> 8
    if region == 0:
        return (v, t, p)
    elif region == 1:
        return (q, v, p)
    elif region == 2:
        return (p, v, t)
    elif region == 3:
        return (p, q, v)
    elif region == 4:
        return (t, p, v)
    else:
        return (v, p, q)


def clamp_color(color):
    """
    Ensure a color is a 3-tuple of ints in 0..255.
    Also accepts a single int or float for grayscale.
    """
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


def blend_colors(c1, c2, alpha=0.5):
    """
    Blend two colors. alpha is weight of c2 (0.0 = c1, 1.0 = c2).
    """
    alpha = max(0.0, min(1.0, float(alpha)))
    inv = 1.0 - alpha
    return (
        int(c1[0] * inv + c2[0] * alpha),
        int(c1[1] * inv + c2[1] * alpha),
        int(c1[2] * inv + c2[2] * alpha),
    )


def rainbow_palette(n):
    """
    Generate a list of `n` evenly-spaced rainbow colors.
    """
    if n <= 0:
        return []
    return [wheel(int(i * 255 / n)) for i in range(n)]
