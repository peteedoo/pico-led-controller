"""
sequencer.py — 16-Step Pattern Sequencer for Drum Pad

Records and plays back rhythmic patterns on the 4×4 keypad grid.
Each of the 16 keys can hold one or more drum hits per pattern.

Features:
- 16-step grid (4×4 keys = 16 steps)
- Variable pattern length (1-16 steps)
- Record mode: tap keys in real-time while clock runs
- Step edit mode: navigate and toggle individual hits
- BPM control with tap tempo
- Pattern save/load to flash (as JSON or binary)
- Loop with visual step indicator on keypad LEDs
"""

import time
import json
import os


class Sequencer:
    """
    Step sequencer for a 4×4 drum grid.

    Each step (key) can trigger 0-N drum voices.
    The grid is navigated as 16 steps in a loop.

    Internal representation:
      steps = [  # 16 entries, one per key/step
        [("kick", 100), ("hat", 80)],   # step 0: kick + hat
        [("hat", 80)],                   # step 1: just hat
        [],                              # step 2: silence
        ...
      ]
    """

    def __init__(self, num_steps=16, bpm=120):
        self.num_steps = num_steps
        self.bpm = max(20, min(300, int(bpm)))
        self._ms_per_step = 60000 // (self.bpm * 4)  # 16th notes

        self._patterns = {}  # name → pattern data
        self._current_pattern = self._blank_pattern()
        self._pattern_name = "pattern_01"

        self._step = 0          # current playback step
        self._playing = False     # is playback active?
        self._recording = False   # is recording?
        self._last_tick = 0       # ms timestamp

        # For record mode: capture presses with step timestamps
        self._record_buffer = []  # [(step, voice_name, velocity), ...]

    # ── Pattern data ──────────────────────────────────────────────────────

    def _blank_pattern(self):
        return [[] for _ in range(self.num_steps)]

    def clear(self):
        """Clear current pattern."""
        self._current_pattern = self._blank_pattern()

    def set_step(self, step, voices):
        """
        Set voices for a step.
        voices = [(name, velocity), ...] or single name string.
        """
        step = step % self.num_steps
        if isinstance(voices, str):
            voices = [(voices, 100)]
        self._current_pattern[step] = list(voices)

    def add_hit(self, step, voice, velocity=100):
        """Add a drum hit to a step (appends, doesn't replace)."""
        step = step % self.num_steps
        hits = self._current_pattern[step]
        # Remove if already present (toggle behavior)
        filtered = [h for h in hits if h[0] != voice]
        if len(filtered) == len(hits):
            filtered.append((voice, velocity))
        self._current_pattern[step] = filtered

    def remove_hit(self, step, voice):
        """Remove a specific voice from a step."""
        step = step % self.num_steps
        self._current_pattern[step] = [h for h in self._current_pattern[step] if h[0] != voice]

    def get_step(self, step):
        """Return list of (voice, velocity) for a step."""
        return list(self._current_pattern[step % self.num_steps])

    def has_hit(self, step, voice):
        """Check if a step contains a specific voice."""
        return any(h[0] == voice for h in self._current_pattern[step % self.num_steps])

    # ── Playback ──────────────────────────────────────────────────────────

    def play(self):
        """Start playback from current step."""
        self._playing = True
        self._last_tick = time.ticks_ms()

    def stop(self):
        """Stop playback."""
        self._playing = False
        self._step = 0

    def pause(self):
        """Pause without resetting step."""
        self._playing = False

    def is_playing(self):
        return self._playing

    def tick(self, on_trigger=None):
        """
        Call frequently in main loop. When a step advances,
        calls on_trigger(step, [(voice, velocity), ...]) for each hit.
        Returns the current step index.
        """
        now = time.ticks_ms()

        if self._playing:
            elapsed = time.ticks_diff(now, self._last_tick)
            if elapsed >= self._ms_per_step:
                self._last_tick = now
                hits = self._current_pattern[self._step]
                if hits and on_trigger:
                    on_trigger(self._step, hits)
                # Advance
                self._step = (self._step + 1) % self.num_steps

        # In record mode, also capture the current step for incoming presses
        if self._recording:
            return self._step

        return self._step

    def current_step(self):
        return self._step

    # ── Recording ─────────────────────────────────────────────────────────

    def record(self, enabled=True):
        """Enable/disable recording. When recording, presses are quantized."""
        self._recording = enabled
        if enabled:
            self.play()  # start playing to give a clock

    def record_hit(self, voice, velocity=100):
        """
        Record a hit at the CURRENT step (called when a pad is pressed
        while recording is active). Quantizes to the current sequencer step.
        """
        if not self._recording:
            return
        step = self._step
        self.add_hit(step, voice, velocity)

    # ── BPM / Timing ──────────────────────────────────────────────────────

    def set_bpm(self, bpm):
        self.bpm = max(20, min(300, int(bpm)))
        self._ms_per_step = 60000 // (self.bpm * 4)

    def get_bpm(self):
        return self.bpm

    def tap_tempo(self):
        """
        Tap tempo: call this when the user taps a button.
        Averages the last 4 taps to compute BPM.
        """
        now = time.ticks_ms()
        if not hasattr(self, '_tap_times'):
            self._tap_times = []
        self._tap_times.append(now)
        # Keep last 5 taps
        while len(self._tap_times) > 5:
            self._tap_times.pop(0)

        if len(self._tap_times) >= 2:
            intervals = []
            for i in range(1, len(self._tap_times)):
                dt = time.ticks_diff(self._tap_times[i], self._tap_times[i-1])
                intervals.append(dt)
            avg = sum(intervals) / len(intervals)
            # 4 taps = 4 quarter notes? Actually we're tapping on beats
            # Let's say tap = quarter note. Step is 16th note, so 4 steps per tap.
            # If avg ms per tap, BPM = 60000 / avg
            bpm = int(60000 / avg)
            self.set_bpm(bpm)
            return bpm
        return None

    # ── Pattern I/O ───────────────────────────────────────────────────────

    def save(self, name=None, path="/patterns"):
        """Save current pattern to flash as JSON."""
        name = name or self._pattern_name
        try:
            os.mkdir(path)
        except OSError:
            pass
        filepath = f"{path}/{name}.json"
        data = {
            "name": name,
            "bpm": self.bpm,
            "steps": self._current_pattern,
        }
        with open(filepath, "w") as f:
            json.dump(data, f)
        return filepath

    def load(self, name=None, path="/patterns"):
        """Load a pattern from flash."""
        name = name or self._pattern_name
        filepath = f"{path}/{name}.json"
        try:
            with open(filepath, "r") as f:
                data = json.load(f)
            self._current_pattern = data.get("steps", self._blank_pattern())
            self.set_bpm(data.get("bpm", 120))
            self._pattern_name = name
            return True
        except Exception:
            return False

    def list_patterns(self, path="/patterns"):
        """Return list of saved pattern names."""
        try:
            files = os.listdir(path)
            return [f.replace(".json", "") for f in files if f.endswith(".json")]
        except OSError:
            return []

    # ── Utility ───────────────────────────────────────────────────────────

    def get_active_voices(self):
        """Return set of all voice names used in current pattern."""
        voices = set()
        for step in self._current_pattern:
            for voice, _ in step:
                voices.add(voice)
        return voices

    def duplicate(self):
        """Return a copy of the current pattern data."""
        return [list(step) for step in self._current_pattern]

    def set_pattern(self, pattern_data):
        """Replace current pattern with external data."""
        if len(pattern_data) == self.num_steps:
            self._current_pattern = [list(step) for step in pattern_data]
