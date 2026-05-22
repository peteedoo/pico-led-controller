"""
drumpad.py — Main Drum Pad Application for Pico RGB Keypad

Combines the keypad, sampler, and sequencer into a playable
DJ drum machine with multiple modes and visual feedback.

Modes:
  PLAY     — trigger drums live, sequencer runs in background
  RECORD   — record pattern by playing pads (quantized)
  STEP     — step-by-step pattern editing
  SELECT   — select pattern / load / save
  SETTINGS — BPM, brightness, MIDI toggle, etc.

Visual feedback:
  - Idle keys: dim color per assigned drum
  - Active playing: bright flash
  - Current sequencer step: pulsing beat indicator
  - Record mode: keys pulse red
  - Step edit: cursor blinks, hit keys glow
"""

import time
import math
from keypad import RGBKeypad
from sampler import DrumSampler
from sequencer import Sequencer

# ── Color palette ────────────────────────────────────────────────────────

OFF        = (0, 0, 0)
WHITE      = (255, 255, 255)
RED        = (255, 0, 0)
GREEN      = (0, 255, 0)
BLUE       = (0, 0, 255)
YELLOW     = (255, 255, 0)
MAGENTA    = (255, 0, 255)
CYAN       = (0, 255, 255)
ORANGE     = (255, 100, 0)
PURPLE     = (100, 0, 255)
PINK       = (255, 50, 100)

# Drum → color mapping
DRUM_COLORS = {
    "kick":    RED,
    "snare":   WHITE,
    "hat":     YELLOW,
    "clap":    ORANGE,
    "tom":     BLUE,
    "tom_hi":  CYAN,
    "rim":     PINK,
    "cowbell": MAGENTA,
    "cymbal":  PURPLE,
}

# Default drum assignments for 4×4 grid
# Each key maps to a drum voice name
DEFAULT_ASSIGNMENTS = [
    "kick",   "snare",  "hat",     "clap",
    "tom",    "tom_hi", "rim",     "cowbell",
    "cymbal", "kick",   "snare",   "hat",
    "clap",   "tom",    "tom_hi",  "rim",
]


class DrumPad:
    """
    Full drum machine application.
    """

    MODES = ["play", "record", "step", "select", "settings"]

    def __init__(self, keypad=None, sampler=None, sequencer=None):
        # Hardware (use defaults if not provided)
        self.keypad = keypad or RGBKeypad()
        self.sampler = sampler or DrumSampler(use_pwm=True, use_midi=False)
        self.seq = sequencer or Sequencer(bpm=120)

        # State
        self.mode = "play"
        self._last_mode = "play"
        self._assignments = list(DEFAULT_ASSIGNMENTS)
        self._muted = set()        # muted voices
        self._solo = None          # solo voice name or None
        self._step_edit_cursor = 0 # for step edit mode
        self._select_index = 0     # for select mode
        self._show_beat_flash = 0  # ms counter for beat flash
        self._pattern_names = []

        # Timing
        self._last_scan = 0
        self._scan_interval = 15   # ms between keypad scans

    # ── Main loop ──────────────────────────────────────────────────────────

    def tick(self):
        """
        Call this as fast as possible in your main loop.
        Handles keypad scanning, sequencer clock, sampler audio,
        and LED updates.
        """
        now = time.ticks_ms()

        # 1. Audio sample pump
        self.sampler.tick()

        # 2. Keypad scan (throttled)
        if time.ticks_diff(now, self._last_scan) >= self._scan_interval:
            self._last_scan = now
            self.keypad.scan()
            self._handle_input()

        # 3. Sequencer tick
        step = self.seq.tick(on_trigger=self._on_sequencer_hit)

        # 4. LED update
        self._update_leds(step)

    # ── Input handling ────────────────────────────────────────────────────

    def _handle_input(self):
        """Process just-pressed keys based on current mode."""
        pressed = self.keypad.get_just_pressed()
        if not pressed:
            return

        for key in pressed:
            handler = getattr(self, f"_handle_{self.mode}", self._handle_play)
            handler(key)

    def _handle_play(self, key):
        """Play mode: press key → trigger drum."""
        voice = self._assignments[key]
        self._trigger(voice)

    def _handle_record(self, key):
        """Record mode: press key → trigger + record to current step."""
        voice = self._assignments[key]
        self._trigger(voice)
        self.seq.record_hit(voice)

    def _handle_step(self, key):
        """Step edit mode: press key → toggle drum at current cursor step."""
        cursor = self._step_edit_cursor
        voice = self._assignments[key]
        if self.seq.has_hit(cursor, voice):
            self.seq.remove_hit(cursor, voice)
        else:
            self.seq.add_hit(cursor, voice, velocity=100)

    def _handle_select(self, key):
        """Select mode: keys choose pattern or action."""
        names = self._pattern_names
        if key < len(names):
            loaded = self.seq.load(names[key])
            if loaded:
                self.mode = self._last_mode
                print(f"Loaded: {names[key]}")

    def _handle_settings(self, key):
        """Settings mode: keys adjust parameters."""
        # Key mapping for settings:
        # 0: BPM down 5    1: BPM up 5    2: tap tempo    3: toggle play
        # 4: mute group A  5: mute group B  6: solo toggle  7: save
        # 8: load          9: clear pattern 10: brightness- 11: brightness+
        # 12: unused       13: unused      14: unused      15: back to play
        if key == 0:
            self.seq.set_bpm(self.seq.get_bpm() - 5)
            print(f"BPM: {self.seq.get_bpm()}")
        elif key == 1:
            self.seq.set_bpm(self.seq.get_bpm() + 5)
            print(f"BPM: {self.seq.get_bpm()}")
        elif key == 2:
            bpm = self.seq.tap_tempo()
            if bpm:
                print(f"Tap tempo: {bpm} BPM")
        elif key == 3:
            if self.seq.is_playing():
                self.seq.pause()
                print("Paused")
            else:
                self.seq.play()
                print("Playing")
        elif key == 7:
            path = self.seq.save()
            print(f"Saved to {path}")
        elif key == 8:
            self._pattern_names = self.seq.list_patterns()
            print(f"Patterns: {self._pattern_names}")
        elif key == 9:
            self.seq.clear()
            print("Pattern cleared")
        elif key == 10:
            self.keypad.brightness = max(0.05, self.keypad.brightness - 0.1)
            print(f"Brightness: {self.keypad.brightness:.1%}")
        elif key == 11:
            self.keypad.brightness = min(1.0, self.keypad.brightness + 0.1)
            print(f"Brightness: {self.keypad.brightness:.1%}")
        elif key == 15:
            self.mode = "play"
            print("Back to PLAY")

    # ── Trigger logic ─────────────────────────────────────────────────────

    def _trigger(self, voice, velocity=100):
        """Trigger a drum voice, respecting mute/solo."""
        if voice in self._muted:
            return
        if self._solo is not None and voice != self._solo:
            return
        self.sampler.trigger(voice)
        self._show_beat_flash = time.ticks_ms()

    def _on_sequencer_hit(self, step, hits):
        """Callback when sequencer reaches a step with hits."""
        for voice, vel in hits:
            self._trigger(voice, vel)

    # ── Mode switching ─────────────────────────────────────────────────────

    def set_mode(self, mode):
        if mode in self.MODES:
            self._last_mode = self.mode
            self.mode = mode
            if mode == "record":
                self.seq.record(True)
                print("RECORD mode — play to quantize!")
            elif mode == "play" and self._last_mode == "record":
                self.seq.record(False)
                print("PLAY mode")
            elif mode == "select":
                self._pattern_names = self.seq.list_patterns()
                print(f"SELECT — {len(self._pattern_names)} patterns")
            elif mode == "step":
                self._step_edit_cursor = 0
                print("STEP edit mode")
            elif mode == "settings":
                print("SETTINGS mode")

    def toggle_play(self):
        """Toggle sequencer playback."""
        if self.seq.is_playing():
            self.seq.pause()
        else:
            self.seq.play()

    # ── LED visuals ────────────────────────────────────────────────────────

    def _update_leds(self, step):
        kp = self.keypad
        now = time.ticks_ms()

        # Flash decay for beat hits
        flash_age = time.ticks_diff(now, self._show_beat_flash)
        flash_active = flash_age < 100  # 100ms flash

        if self.mode == "play":
            for k in range(16):
                voice = self._assignments[k]
                base = DRUM_COLORS.get(voice, WHITE)
                # Dim idle, bright on current sequencer step
                is_current = (k == step) and self.seq.is_playing()
                if is_current:
                    # Beat indicator: bright pulse on current step
                    pulse = int((math.sin(now / 50) + 1) / 2 * 100)
                    kp.set_key(k, (min(255, base[0] + pulse),
                                   min(255, base[1] + pulse),
                                   min(255, base[2] + pulse)))
                elif flash_active and k == step:
                    kp.set_key(k, WHITE)
                else:
                    # Idle: muted drums are very dim
                    if voice in self._muted or (self._solo and voice != self._solo):
                        kp.set_key(k, tuple(int(c * 0.1) for c in base))
                    else:
                        kp.set_key(k, tuple(int(c * 0.3) for c in base))

        elif self.mode == "record":
            for k in range(16):
                voice = self._assignments[k]
                base = DRUM_COLORS.get(voice, WHITE)
                # All keys pulse red-tinted to show recording
                pulse = int((math.sin(now / 80) + 1) / 2 * 80)
                kp.set_key(k, (min(255, base[0] + pulse), base[1] // 3, base[2] // 3))

        elif self.mode == "step":
            for k in range(16):
                voice = self._assignments[k]
                base = DRUM_COLORS.get(voice, WHITE)
                # Cursor blinks on current step
                if k == self._step_edit_cursor:
                    blink = (now // 200) % 2
                    kp.set_key(k, WHITE if blink else OFF)
                elif self.seq.has_hit(self._step_edit_cursor, voice):
                    kp.set_key(k, base)
                else:
                    kp.set_key(k, tuple(int(c * 0.15) for c in base))

        elif self.mode == "select":
            for k in range(16):
                if k < len(self._pattern_names):
                    # Available pattern
                    kp.set_key(k, GREEN)
                else:
                    kp.set_key(k, OFF)

        elif self.mode == "settings":
            # Visual map of what keys do
            colors = [
                BLUE, BLUE, YELLOW, GREEN,
                ORANGE, ORANGE, MAGENTA, GREEN,
                CYAN, RED, PURPLE, PURPLE,
                OFF, OFF, OFF, WHITE,
            ]
            for k in range(16):
                kp.set_key(k, colors[k])

        kp.show()

    # ── Helpers ───────────────────────────────────────────────────────────

    def mute(self, voice):
        self._muted.add(voice)

    def unmute(self, voice):
        self._muted.discard(voice)

    def toggle_mute(self, voice):
        if voice in self._muted:
            self._muted.discard(voice)
        else:
            self._muted.add(voice)

    def set_solo(self, voice):
        self._solo = voice

    def clear_solo(self):
        self._solo = None

    def deinit(self):
        self.seq.stop()
        self.sampler.deinit()
        self.keypad.deinit()
