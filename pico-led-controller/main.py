"""
main.py — Entry point for Pico LED Controller

Runs automatically when Pico boots. Modify DEMO_MODE and parameters below.
"""

import time
import gc
from machine import reset
from ledgrid import LEDGrid
from patterns import (
    pulse, rainbow_cycle, scanner, sparkle,
    plasma, text_scroll, fire_effect, comet,
    color_wipe, theater_chase, running_lights,
)
from colors import RED, GREEN, BLUE, WHITE, MAGENTA, YELLOW, ORANGE, RAINBOW

# Optional WiFi / Web UI (Pico W only; safe to import on non-W boards)
try:
    from wifi import auto_connect, ip_address, is_connected
    from webserver import LEDWebServer
    _HAS_WIFI = True
except Exception:
    _HAS_WIFI = False

# ════════════════════════════════════════════════════════════════════════════
# CONFIGURATION — adjust to your hardware
# ════════════════════════════════════════════════════════════════════════════

WIDTH       = 8          # LEDs per row
HEIGHT      = 8          # Number of rows
PIN         = 0          # GPIO pin for data
LAYOUT      = 'snake'    # 'linear', 'snake', 'snake_col', or custom list
BRIGHTNESS  = 0.3        # 0.0 - 1.0 (start dim to limit current!)
DEMO_MODE   = True       # Set False to skip demos and wait for commands

# WiFi / Web UI (Pico W only)
WEB_ENABLED = False      # Set True to start web server on boot
WIFI_SSID   = "YOUR_WIFI_SSID"
WIFI_PASS   = "YOUR_WIFI_PASSWORD"
WIFI_AP     = False      # If True and STA fails, start access point

# ════════════════════════════════════════════════════════════════════════════

print("Pico LED Controller starting...")
print(f"   Grid: {WIDTH}x{HEIGHT}, Pin: GP{PIN}, Layout: {LAYOUT}")

grid = LEDGrid(width=WIDTH, height=HEIGHT, pin=PIN, layout=LAYOUT, brightness=BRIGHTNESS)

# ── Boot indicator ─────────────────────────────────────────────────────────
grid.fill(GREEN)
grid.show()
time.sleep(0.2)
grid.clear()
grid.show()

# ════════════════════════════════════════════════════════════════════════════
# DEMO SEQUENCE (defined unconditionally so PATTERN / DEMO commands work)
# ════════════════════════════════════════════════════════════════════════════

DEMOS = [
    ("Rainbow cycle", lambda: rainbow_cycle(grid, speed=0.02, cycles=1)),
    ("Pulse",         lambda: pulse(grid, color=BLUE, speed=0.02, cycles=3)),
    ("Scanner",       lambda: scanner(grid, color=RED, speed=0.04, rounds=2)),
    ("Sparkle",       lambda: sparkle(grid, color=WHITE, duration=3.0)),
    ("Plasma",        lambda: plasma(grid, duration=4.0)),
    ("Comet",         lambda: comet(grid, color=MAGENTA, bounces=8)),
]

if DEMO_MODE:
    for name, fn in DEMOS:
        print(f"Running: {name}")
        fn()
        grid.clear()
        grid.show()
        time.sleep(0.2)
    print("Demo complete.")
    gc.collect()

# ── WiFi / Web Server startup ────────────────────────────────────────────
web = None
if WEB_ENABLED and _HAS_WIFI:
    ok = auto_connect(ssid=WIFI_SSID, password=WIFI_PASS, fallback_ap=WIFI_AP)
    if ok:
        ip = ip_address()
        print(f"WiFi ready. Web UI: http://{ip}/")
        web = LEDWebServer(grid, port=80)
        web.start()
    else:
        print("WiFi not available. USB serial only.")
else:
    print("USB serial ready. Set WEB_ENABLED=True for WiFi control.")

# ════════════════════════════════════════════════════════════════════════════
# COMMAND LOOP — read from USB serial (REPL or host script)
# ════════════════════════════════════════════════════════════════════════════

# Simple command parser for host control:
#   SET x y r g b      — set pixel
#   INDEX i r g b      — set pixel by flat index
#   FILL r g b         — fill all
#   RANGE s e r g b    — fill range [start, end)
#   SLICE start r g b ...  — set sequential colors
#   BRIGHT b           — brightness 0.0-1.0
#   GAMMA g            — gamma correction (1.0 = off, 2.2 = default)
#   SHOW               — push buffer
#   CLEAR              — clear and show
#   MAP                — print coordinate map
#   STATUS             — show grid info
#   DEMO               — run demo sequence
#   PATTERN <name>     — run pattern once
#   TEXT <string>      — scroll text (uppercased automatically)
#   SHIFT dir steps    — shift pixels (up|down|left|right)
#   ROTATE steps       — rotate flat buffer
#   REBOOT             — soft reboot Pico
#   HELP               — show commands

def _parse_rgb(parts, start_idx):
    """Helper to parse RGB from command parts starting at index."""
    if len(parts) < start_idx + 3:
        raise ValueError("Need r g b values")
    return (int(parts[start_idx]), int(parts[start_idx + 1]), int(parts[start_idx + 2]))

def _safe_int(s, default=0):
    try:
        return int(s)
    except Exception:
        return default

def _safe_float(s, default=0.0):
    try:
        return float(s)
    except Exception:
        return default

def run_command(raw_line):
    # Preserve original case for TEXT command; uppercase everything else
    line = raw_line.strip()
    if not line:
        return

    # Split into tokens, but preserve case for text after TEXT command
    if line.upper().startswith("TEXT "):
        parts = line.split()
        # Reconstruct the text part with original case
        text_content = raw_line.strip()[5:]
        parts = ["TEXT"] + text_content.split()
    else:
        parts = line.upper().split()

    if not parts:
        return
    cmd = parts[0]

    try:
        if cmd == "SET" and len(parts) >= 6:
            _, x, y, r, g, b = parts
            grid.set_pixel(int(x), int(y), (int(r), int(g), int(b)))
            print(f"OK: pixel ({x},{y}) = ({r},{g},{b})")

        elif cmd == "INDEX" and len(parts) >= 5:
            _, i, r, g, b = parts
            grid.set_index(int(i), (int(r), int(g), int(b)))
            print(f"OK: index {i} = ({r},{g},{b})")

        elif cmd == "FILL" and len(parts) >= 4:
            _, r, g, b = parts
            grid.fill((int(r), int(g), int(b)))
            print(f"OK: fill ({r},{g},{b})")

        elif cmd == "RANGE" and len(parts) >= 6:
            _, s, e, r, g, b = parts
            grid.set_range(int(s), int(e), (int(r), int(g), int(b)))
            print(f"OK: range [{s},{e}) = ({r},{g},{b})")

        elif cmd == "SLICE":
            # SLICE start r g b [r g b ...]
            if len(parts) < 5:
                raise ValueError("SLICE start r g b ...")
            start = int(parts[1])
            colors = []
            idx = 2
            while idx + 2 < len(parts):
                colors.append((int(parts[idx]), int(parts[idx+1]), int(parts[idx+2])))
                idx += 3
            grid.set_slice(start, colors)
            print(f"OK: slice at {start} with {len(colors)} colors")

        elif cmd == "BRIGHT" and len(parts) >= 2:
            _, b = parts
            grid.set_brightness(float(b))
            print(f"OK: brightness = {b}")

        elif cmd == "GAMMA" and len(parts) >= 2:
            _, g = parts
            grid.set_gamma(float(g))
            print(f"OK: gamma = {g}")

        elif cmd == "SHOW":
            grid.show()
            print("OK: shown")

        elif cmd == "CLEAR":
            grid.clear()
            grid.show()
            print("OK: cleared")

        elif cmd == "MAP":
            for row in grid.pixel_map:
                print(" ".join(f"{v:3d}" for v in row))

        elif cmd == "STATUS":
            print(f"Grid: {grid.width}x{grid.height}  Pixels: {grid.num_pixels}")
            print(f"Brightness: {grid.brightness}")

        elif cmd == "DEMO":
            print("OK: running demo...")
            for name, fn in DEMOS:
                print(f"  {name}")
                fn()
                grid.clear()
                grid.show()
                time.sleep(0.2)
            gc.collect()

        elif cmd == "PATTERN" and len(parts) >= 2:
            pname = parts[1].upper()
            pat_map = {
                "RAINBOW": lambda: rainbow_cycle(grid, cycles=1),
                "PULSE":   lambda: pulse(grid, cycles=2),
                "SCANNER": lambda: scanner(grid, rounds=2),
                "SPARKLE": lambda: sparkle(grid, duration=3),
                "PLASMA":  lambda: plasma(grid, duration=4),
                "COMET":   lambda: comet(grid, bounces=6),
                "FIRE":    lambda: fire_effect(grid, duration=4),
                "WIPE":    lambda: color_wipe(grid),
                "CHASE":   lambda: theater_chase(grid),
                "RUN":     lambda: running_lights(grid),
            }
            if pname in pat_map:
                print(f"OK: pattern {pname}")
                pat_map[pname]()
                gc.collect()
            else:
                print(f"ERR: unknown pattern '{pname}'")

        elif cmd == "TEXT" and len(parts) >= 2:
            # parts[1:] may be multiple words if we preserved splitting
            text = " ".join(parts[1:])
            print(f"OK: text '{text}'")
            text_scroll(grid, text, color=WHITE, speed=0.1)

        elif cmd == "SHIFT" and len(parts) >= 3:
            direction = parts[1].lower()
            steps = _safe_int(parts[2], 1)
            wrap = False
            if len(parts) >= 4 and parts[3] == "WRAP":
                wrap = True
            grid.shift(direction, steps, wrap=wrap)
            print(f"OK: shift {direction} {steps} wrap={wrap}")

        elif cmd == "ROTATE" and len(parts) >= 2:
            steps = _safe_int(parts[1], 1)
            grid.rotate(steps)
            print(f"OK: rotate {steps}")

        elif cmd == "REBOOT":
            print("OK: rebooting...")
            grid.deinit()
            time.sleep(0.2)
            reset()

        elif cmd == "HELP":
            print("""
Commands:
  SET x y r g b      — set pixel (x,y) to RGB
  INDEX i r g b      — set pixel by flat index
  FILL r g b         — fill all
  RANGE s e r g b    — fill index range [s, e)
  SLICE start r g b [r g b ...] — set sequential colors
  BRIGHT b           — set brightness 0.0-1.0
  GAMMA g            — set gamma correction (1.0=off, 2.2=default)
  SHOW               — push buffer to LEDs
  CLEAR              — clear and show
  MAP                — print coordinate→index map
  STATUS             — grid size & settings
  DEMO               — run all demos
  PATTERN <name>     — run one pattern
                     (RAINBOW|PULSE|SCANNER|SPARKLE|PLASMA|COMET|FIRE|WIPE|CHASE|RUN)
  TEXT <string>      — scroll text (preserves case)
  SHIFT dir steps [WRAP] — shift pixels (up|down|left|right)
  ROTATE steps       — rotate flat buffer
  REBOOT             — soft reboot Pico
  HELP               — this text
""")
        else:
            print(f"ERR: unknown command '{cmd}'")

    except Exception as e:
        print(f"ERR: {e}")


# Main loop: handle serial commands + HTTP requests
print("Waiting for commands. Type HELP for list.")

while True:
    try:
        # If web server is running, handle one HTTP request (non-blocking)
        if web is not None:
            web.handle_request(timeout_ms=10)

        # Check for serial input (non-blocking isn't built into MicroPython input(),
        # but we can use a short timeout approach with sys.stdin if available.
        # For simplicity, we just call input() which blocks until a line arrives.)
        line = input()
        run_command(line)

    except KeyboardInterrupt:
        grid.clear()
        grid.show()
        grid.deinit()
        if web:
            web.stop()
        print("Shutdown.")
        break
    except Exception as e:
        print(f"Loop error: {e}")
