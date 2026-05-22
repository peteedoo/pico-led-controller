# Pi Pico Addressable LED Controller

A MicroPython program for Raspberry Pi Pico to control WS2812B (NeoPixel) individually addressable LEDs with a 2D layout system, gamma correction, and serial command interface.

**Memory-safe** for long strips: sparkle and fire effects use flat bytearrays instead of nested Python lists, avoiding GC stalls on 300+ LED setups.

## Hardware Setup

**Power Requirements:**
- **≤ 20 LEDs:** Can often power from Pico's 3V3 (max ~250 mA).
- **> 20 LEDs:** Use an external 5V supply rated for your strip.
  - Rule of thumb: 60 mA per LED at full white, max brightness.
  - Example: 8×8 matrix = 64 LEDs → ~3.8 A at full white. Use external 5V/4A supply.
- **Always** connect Pico GND to LED power supply GND (common ground).

**Components:**
- Raspberry Pi Pico (or Pico W)
- WS2812B LED strip/matrix
- 330–470 Ω resistor on data line
- 1000 µF capacitor across power rails (recommended for many LEDs)

**Wiring:**
```
Pico GPIO 0  → 330Ω resistor → WS2812B DATA IN
Pico GND     → WS2812B GND
5V Supply    → WS2812B 5V   (external supply if >20 LEDs)
Pico GND     → 5V Supply GND (common ground!)
```

## Files

1. **`main.py`** — Entry point, demo patterns, serial command loop
2. **`ledgrid.py`** — Layout engine, coordinate mapping, gamma correction, 1D strip API
3. **`colors.py`** — Color utilities, palettes, HSV support, blending
4. **`patterns.py`** — Built-in animation patterns (2D matrix + 1D strip)

## WiFi Web UI (Pico W)

If you have a **Raspberry Pi Pico W**, enable the built-in web control panel:

1. Edit `main.py`:
```python
WEB_ENABLED = True
WIFI_SSID   = "YourNetwork"
WIFI_PASS   = "YourPassword"
```

2. Copy `wifi.py` and `webserver.py` to the Pico alongside the other files.

3. Boot the Pico. It connects to WiFi and prints the IP address:
```
WiFi ready. Web UI: http://192.168.1.42/
```

4. Open that IP in any browser. You get a control panel with:
   - **Pattern buttons** — trigger animations instantly
   - **Color picker** — choose any color
   - **Brightness slider** — live adjustment
   - **8×8 pixel matrix** — click individual LEDs to toggle
   - **FILL / CLEAR / SHOW** buttons

The web UI works best with an **8×8 matrix** but all API endpoints function for any grid size or 1D strip.

### REST API

`POST /api` with JSON body:
```json
{"action": "set", "x": 3, "y": 4, "r": 255, "g": 0, "b": 128}
{"action": "fill", "r": 255, "g": 255, "b": 255}
{"action": "clear"}
{"action": "show"}
{"action": "brightness", "value": 0.5}
{"action": "pattern", "name": "rainbow"}
```

`GET /api/status` returns grid info:
```json
{"ok": true, "pixels": 64, "width": 8, "height": 8, "brightness": 0.3}
```

### Access Point Mode

If you don't have WiFi credentials handy, set:
```python
WIFI_AP = True
```

The Pico will create its own network (`PicoLED` / password `picopicopico`). Connect your phone/laptop to it and browse to `http://192.168.4.1/`.

---

## Quick Start

1. Install MicroPython on Pico (via [micropython.org/download/rp2-pico](https://micropython.org/download/?port=rp2-pico))
2. Copy all `.py` files to Pico root filesystem
3. Pico runs `main.py` automatically on boot
4. Connect to REPL (serial or Thonny) to interact live

```python
from ledgrid import LEDGrid
from patterns import pulse, rainbow_cycle, sparkle, color_wipe, theater_chase

# 8×8 matrix, snaking wiring, pin GP0
grid = LEDGrid(width=8, height=8, pin=0, layout='snake', brightness=0.3)

# Set single LED by coordinate
grid.set_pixel(3, 4, (255, 0, 128))  # x=3, y=4, magenta
grid.show()

# 1D strip usage (300 LEDs in a single row)
strip = LEDGrid(width=300, height=1, pin=0, layout='linear', brightness=0.5)
strip.set_index(0, (255, 0, 0))      # first LED red
strip.set_range(0, 50, (0, 255, 0))  # first 50 green
strip.set_slice(100, [(255,0,0), (0,255,0), (0,0,255)])  # RGB sequence
strip.show()

# Fill all
grid.fill((255, 255, 255))
grid.show()

# Run a pattern
pulse(grid, color=(0, 100, 255), speed=0.05)
color_wipe(strip, color=(255, 0, 0), speed=0.01)
```

## Layout Wiring Types

| Layout | Description |
|--------|-------------|
| `linear` | Straight line: 0,1,2,3… |
| `snake` | Zig-zag rows: →←→← |
| `snake_col` | Zig-zag columns: ↓↑↓↑ |
| Custom list | `[[0,1,2...], ...]` — your own `pixel_map` |

## Serial Commands

When connected via USB serial / REPL, type commands:

```
SET 3 4 255 0 128    # set pixel x=3 y=4 to RGB(255,0,128)
INDEX 0 255 0 0      # set flat index 0 to red
FILL 255 255 255     # fill all white
RANGE 0 50 255 0 0   # fill indices [0, 50) red
SLICE 10 255 0 0 0 255 0  # set index 10=red, 11=green
BRIGHT 0.5           # set global brightness (0.0-1.0)
GAMMA 2.2            # set gamma correction (1.0 = off)
SHOW                 # push buffer to LEDs
CLEAR                # clear and show
MAP                  # print coordinate→index map
STATUS               # grid size & settings
DEMO                 # run demo sequence
PATTERN rainbow      # start a pattern (see list below)
TEXT hello           # scroll text
SHIFT right 1        # shift pixels right by 1
SHIFT left 2 WRAP    # wrap-around shift
ROTATE 10            # rotate flat buffer by 10
REBOOT               # soft reboot Pico
HELP                 # show command list
```

**Available patterns:** `RAINBOW`, `PULSE`, `SCANNER`, `SPARKLE`, `PLASMA`, `COMET`, `FIRE`, `WIPE`, `CHASE`, `RUN`

Press **Ctrl+C** during a pattern to interrupt it.

## Performance Tips

- Up to ~300 LEDs comfortably at 60 FPS in MicroPython
- For thousands of LEDs, consider C/C++ (Pico SDK + pio_ws2812)
- Lower `brightness` reduces power draw and makes colors look better
- Use `gc.collect()` periodically in long-running loops

## API Details

### `LEDGrid(...)`
- `width`, `height` — grid dimensions
- `pin` — GPIO pin number
- `layout` — wiring pattern (see above)
- `brightness` — 0.0 to 1.0
- `sm_id` — PIO StateMachine 0-7 (default 0)
- `gamma` — gamma correction exponent (default 2.2)

### 1D / Strip API
- `set_index(i, color)` — set pixel by flat index
- `get_index(i)` — read pixel by flat index
- `set_range(start, end, color)` — fill index range `[start, end)`
- `set_slice(start, colors)` — write a sequence of colors starting at `start`
- `rotate(steps)` — rotate the flat buffer
- `shift(direction, steps, wrap, fill_color)` — shift `up|down|left|right`

### Buffer / Blending
- `copy()` — return a copy of the logical buffer as `bytearray`
- `load_buffer(data)` — load a flat `bytearray` of RGB values
- `blend(other, alpha=0.5)` — blend with another grid or color list

### Drawing Primitives
- `set_pixel(x, y, color)`, `get_pixel(x, y)`
- `fill(color)`, `clear()`, `show()`
- `hline(y, color)`, `vline(x, color)`
- `rect(x, y, w, h, color, fill=False)`
- `circle(cx, cy, radius, color)`
- `text(char, x, y, color, font=None)`

## Patterns

| Pattern | Description | Best For |
|---------|-------------|----------|
| `pulse` | Breathing brightness fade | Any grid/strip |
| `rainbow_cycle` | Rotating rainbow | Any grid/strip |
| `scanner` | Larson scanner (Knight Rider) | Wide matrices |
| `sparkle` | Random sparkles with fade trail | Any size |
| `plasma` | Sine-wave plasma field | Matrices |
| `text_scroll` | Scroll text horizontally | Height ≥ 5 |
| `fire_effect` | Doom-style fire | Height ≥ 8 |
| `comet` | Bouncing comet with tail | Matrices |
| `color_wipe` | Fill strip one pixel at a time | 1D strips |
| `theater_chase` | Crawling spaced lights | 1D strips |
| `running_lights` | Running block with fading tail | 1D strips |

All patterns accept `speed=` (seconds per frame). Duration-based patterns also accept `duration=`.

### Gamma Correction
The grid applies gamma correction and brightness at `show()` time, so the internal buffer always stores the logical color you set. Changing `brightness` or `gamma` does not destroy the original values.

### PIO Timing Notes
The WS2812B driver uses the RP2040 PIO at **8 MHz** with a fixed clock divider. This means **overclocking the Pico system clock does not affect LED timing**. The current timing is the canonical MicroPython configuration (T0H = 0.25 µs, T1H = 0.875 µs). T0H sits exactly at the WS2812B datasheet minimum; genuine LEDs and most clones handle it fine. Add a 330–470 Ω series resistor on the data line if you see flicker.

---

Built for Pete's homelab projects. Extend as needed.
