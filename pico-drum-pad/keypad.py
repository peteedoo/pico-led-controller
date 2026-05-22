"""
keypad.py — RGB Keypad Driver for Pico RGB Keypad Base (Pimoroni or compatible)

Controls a 4×4 matrix of buttons with per-key APA102 RGB LEDs.

Hardware interface:
- Buttons: 4×4 matrix scanned via shift register or direct GPIO rows/cols
- LEDs: APA102 (DotStar) protocol — data + clock, 2-wire

Pin defaults (Pimoroni Pico RGB Keypad Base):
  LED_DAT = GP15
  LED_CLK = GP14
  Button rows = GP[0,1,2,3]  (or shift register on some boards)
  Button cols = GP[4,5,6,7]

This module is generic enough to work with custom builds too.
"""

import rp2
from machine import Pin, PWM
import array
import time

# ── PIO Program for APA102 (DotStar) LEDs ─────────────────────────────────
# APA102 protocol: 32 bits per LED = 0xFF (brightness) + BB GG RR
# Clock is idle high, data on rising edge, MSB first.
# We bit-bang at ~2 MHz via PIO sideset on clock pin.

@rp2.asm_pio(
    sideset_init=rp2.PIO.OUT_HIGH,
    out_shiftdir=rp2.PIO.SHIFT_LEFT,
    autopull=True,
    pull_thresh=32,
)
def _apa102():
    # 32 bits per LED word
    label("bitloop")
    out(x, 1)               .side(0)    [1]  # data bit → data pin
    nop()                   .side(1)    [1]  # clock rises, data latched
    jmp(not_x, "zero")      .side(1)    [0]
    jmp("bitloop")          .side(1)    [1]  # data=1: clock stays high longer
    label("zero")
    nop()                   .side(0)    [1]  # data=0: clock drops


class RGBKeypad:
    """
    4×4 RGB keypad with button scanning and APA102 LED control.

    Parameters
    ----------
    led_dat : int
        GPIO pin for APA102 data.
    led_clk : int
        GPIO pin for APA102 clock.
    row_pins : list[int]
        4 GPIO pins for button matrix rows (outputs).
    col_pins : list[int]
        4 GPIO pins for button matrix columns (inputs with pull-down).
    brightness : float
        LED global brightness, 0.0-1.0 (start dim!).
    sm_id : int
        PIO StateMachine ID (0-7). Default 1 (keep 0 free for WS2812).
    """

    NUM_KEYS = 16
    ROWS = 4
    COLS = 4

    # Key index layout (row-major, matching physical keypad)
    # Row 0: keys 0,1,2,3   (top)
    # Row 1: keys 4,5,6,7
    # Row 2: keys 8,9,10,11
    # Row 3: keys 12,13,14,15 (bottom)

    def __init__(self, led_dat=15, led_clk=14,
                 row_pins=[0,1,2,3], col_pins=[4,5,6,7],
                 brightness=0.2, sm_id=1):
        self.brightness = max(0.0, min(1.0, float(brightness)))
        self._sm_id = sm_id

        # LED PIO StateMachine
        self._sm = rp2.StateMachine(
            sm_id, _apa102,
            freq=2_000_000,
            out_base=Pin(led_dat, Pin.OUT),
            sideset_base=Pin(led_clk, Pin.OUT),
        )
        self._sm.active(1)

        # Button matrix pins
        self._rows = [Pin(p, Pin.OUT, value=0) for p in row_pins]
        self._cols = [Pin(p, Pin.IN, Pin.PULL_DOWN) for p in col_pins]

        # LED buffer: 16 × (brightness_byte, B, G, R)
        # APA102 frame: start frame (0x00 × 4), then LED frames, stop frame (0xFF × 4)
        self._led_buf = array.array("I", [0] * self.NUM_KEYS)

        # Button state
        self._pressed = [False] * self.NUM_KEYS
        self._just_pressed = [False] * self.NUM_KEYS
        self._just_released = [False] * self.NUM_KEYS
        self._debounce = [0] * self.NUM_KEYS  # ms timestamps

        # Clear LEDs on init
        self.clear()
        self.show()

    # ── LED Control ────────────────────────────────────────────────────────

    def set_key(self, key, color):
        """Set LED color for a single key (0-15). Color is (R, G, B) 0-255."""
        if not (0 <= key < self.NUM_KEYS):
            return
        r, g, b = self._clamp_color(color)
        # APA102 frame: brightness (5-bit + 3 fixed) + B + G + R
        # Brightness byte: 0xE0 | (5-bit value), max 0xFF
        bright = int(self.brightness * 31)
        bright_byte = 0xE0 | max(0, min(31, bright))
        self._led_buf[key] = (bright_byte << 24) | (b << 16) | (g << 8) | r

    def set_all(self, color):
        """Set all keys to the same color."""
        for k in range(self.NUM_KEYS):
            self.set_key(k, color)

    def clear(self):
        """Turn all LEDs off."""
        for k in range(self.NUM_KEYS):
            self._led_buf[k] = 0xE0000000  # brightness=0, colors=0

    def set_brightness(self, value):
        """Change global brightness (0.0-1.0). Re-show to apply."""
        self.brightness = max(0.0, min(1.0, float(value)))
        # Re-encode all current colors with new brightness
        # Since we only store packed values, we'd need to track logical colors separately.
        # For simplicity in this version, brightness change only affects future set_key() calls.

    def show(self):
        """Push LED buffer to APA102 strip."""
        # APA102 frame structure:
        # Start frame: 0x00000000 (32 zero bits)
        # LED frames: 32 bits each (brightness + BGR)
        # End frame: 0xFFFFFFFF (at least ceil(n/16) × 32 one-bits)
        # We send the whole thing as 32-bit words.

        n = self.NUM_KEYS
        # Pre-allocate transmit array: start + leds + end
        # Using array("I") for 32-bit words
        tx = array.array("I", [0] * (1 + n + 1))
        tx[0] = 0x00000000  # start frame
        for i in range(n):
            tx[i + 1] = self._led_buf[i]
        tx[n + 1] = 0xFFFFFFFF  # end frame (simplified)

        self._sm.put(tx, 8)

    # ── Button Scanning ────────────────────────────────────────────────────

    def scan(self):
        """
        Scan button matrix, update pressed/just_pressed/just_released states.
        Call this frequently (e.g., every 10-20ms) in your main loop.
        Returns list of currently pressed keys.
        """
        now = time.ticks_ms()
        DEBOUNCE_MS = 20

        pressed_now = [False] * self.NUM_KEYS

        for row_idx, row_pin in enumerate(self._rows):
            # Drive this row high
            row_pin.value(1)
            time.sleep_us(10)  # settling time

            for col_idx, col_pin in enumerate(self._cols):
                key = row_idx * self.COLS + col_idx
                raw = col_pin.value()
                if raw:
                    pressed_now[key] = True

            row_pin.value(0)

        # Update state with debouncing
        for key in range(self.NUM_KEYS):
            was_pressed = self._pressed[key]
            is_pressed = pressed_now[key]

            if is_pressed and not was_pressed:
                # Potential press — check debounce
                if time.ticks_diff(now, self._debounce[key]) > DEBOUNCE_MS:
                    self._just_pressed[key] = True
                    self._pressed[key] = True
                    self._debounce[key] = now
                else:
                    self._just_pressed[key] = False
            else:
                self._just_pressed[key] = False

            if not is_pressed and was_pressed:
                self._just_released[key] = True
                self._pressed[key] = False
            else:
                self._just_released[key] = False

        return [k for k, p in enumerate(self._pressed) if p]

    def pressed(self, key):
        """Return True if key is currently held down."""
        return 0 <= key < self.NUM_KEYS and self._pressed[key]

    def just_pressed(self, key):
        """Return True if key was pressed since last scan() (one-shot)."""
        return 0 <= key < self.NUM_KEYS and self._just_pressed[key]

    def just_released(self, key):
        """Return True if key was released since last scan() (one-shot)."""
        return 0 <= key < self.NUM_KEYS and self._just_released[key]

    def any_pressed(self):
        """Return True if any key is currently pressed."""
        return any(self._pressed)

    def get_just_pressed(self):
        """Return list of keys just pressed (clears flags)."""
        result = [k for k, v in enumerate(self._just_pressed) if v]
        for k in result:
            self._just_pressed[k] = False
        return result

    # ── Helpers ────────────────────────────────────────────────────────────

    @staticmethod
    def _clamp_color(color):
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

    def deinit(self):
        """Release resources."""
        self.clear()
        self.show()
        self._sm.active(0)
        for p in self._rows:
            p.value(0)

    def __getitem__(self, key):
        """Allow keypad[key] = (r,g,b) syntax."""
        if isinstance(key, slice):
            return [self._led_buf[i] for i in range(*key.indices(self.NUM_KEYS))]
        return self._led_buf[key]

    def __setitem__(self, key, color):
        self.set_key(key, color)
