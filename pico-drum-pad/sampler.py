"""
sampler.py — Drum Synthesizer & Sample Trigger Engine for Pico

Generates drum sounds algorithmically using PWM DAC output.
No SD card or external samples needed — everything is synthesized
on the fly with math.

Also includes hooks for:
- I2S DAC output (PCM5102, UDA1334A)
- UART MIDI output (to external drum machine/synth)

Hardware for PWM audio:
  Pico GPIO 20  → 220Ω resistor → 10µF cap → Audio jack tip
  Pico GND      → Audio jack sleeve
  (Add a 100Ω + 100nF low-pass filter for cleaner sound)
"""

import rp2
from machine import Pin, PWM
import array
import math
import time
import random

# ════════════════════════════════════════════════════════════════════════════
# Sound Synthesis via PWM (simple but effective)
# ════════════════════════════════════════════════════════════════════════════

class DrumSynth:
    """
    Algorithmic drum synthesizer using PWM audio output.

    Each drum voice is generated as a short buffer of samples
    and played back via PWM at ~44.1kHz or ~22kHz (Pico can handle it).

    Voices:
    - KICK: fast pitch-drop sine sweep + short decay
    - SNARE: noise burst + tonal body
    - HAT: high-pass filtered noise, very short
    - CLAP: multiple noise bursts
    - TOM: pitched sine with decay
    - RIM: short click
    - COWBELL: two sine waves
    - CYMBAL: long noise with exponential decay
    """

    SAMPLE_RATE = 22050  # Hz — good balance of quality vs CPU
    BIT_DEPTH = 8        # 0-255 for PWM duty cycle
    MAX_AMP = 127        # centered at 128, max swing ±127

    def __init__(self, pwm_pin=20, sample_rate=None):
        self.sample_rate = sample_rate or self.SAMPLE_RATE
        self.pwm = PWM(Pin(pwm_pin))
        self.pwm.freq(self.sample_rate)
        self.pwm.duty_u16(32768)  # silence (50% duty = 0V with cap coupling)

        # Pre-generate voice buffers (bytes: 0-255)
        self._buffers = {}
        self._generate_all()

        # Playback state
        self._playing = None
        self._play_idx = 0
        self._play_buf = None

    def _generate_all(self):
        """Pre-render all drum sounds into byte buffers."""
        sr = self.sample_rate
        self._buffers = {
            "kick":    self._synth_kick(sr),
            "snare":   self._synth_snare(sr),
            "hat":     self._synth_hat(sr),
            "clap":    self._synth_clap(sr),
            "tom":     self._synth_tom(sr, 150),
            "tom_hi":  self._synth_tom(sr, 250),
            "rim":     self._synth_rim(sr),
            "cowbell": self._synth_cowbell(sr),
            "cymbal":  self._synth_cymbal(sr),
        }

    # ── Individual Voice Generators ────────────────────────────────────────

    def _synth_kick(self, sr, duration_ms=120):
        n = int(sr * duration_ms / 1000)
        buf = bytearray(n)
        freq_start = 150.0
        freq_end = 40.0
        for i in range(n):
            t = i / sr
            progress = i / n
            # Exponential pitch drop
            freq = freq_start * (freq_end / freq_start) ** progress
            # Amplitude envelope: fast attack, exponential decay
            amp = math.exp(-progress * 8.0)
            val = math.sin(2 * math.pi * freq * t) * amp
            buf[i] = int(128 + val * 127)
        return buf

    def _synth_snare(self, sr, duration_ms=150):
        n = int(sr * duration_ms / 1000)
        buf = bytearray(n)
        for i in range(n):
            t = i / sr
            progress = i / n
            # Noise component
            noise = (random.random() * 2 - 1)
            # Tonal body (snare wires rattle around 180-250Hz)
            body = math.sin(2 * math.pi * 200 * t) * 0.3
            # Envelope
            amp = math.exp(-progress * 6.0)
            val = (noise * 0.7 + body) * amp
            buf[i] = int(128 + val * 127)
        return buf

    def _synth_hat(self, sr, duration_ms=40):
        n = max(1, int(sr * duration_ms / 1000))
        buf = bytearray(n)
        for i in range(n):
            progress = i / n
            # White noise with sharp exponential decay
            noise = (random.random() * 2 - 1)
            amp = math.exp(-progress * 15.0)
            val = noise * amp
            buf[i] = int(128 + val * 127)
        return buf

    def _synth_clap(self, sr, duration_ms=120):
        n = int(sr * duration_ms / 1000)
        buf = bytearray(n)
        # Clap is multiple noise bursts
        bursts = [0.0, 0.015, 0.030, 0.045]  # seconds
        for i in range(n):
            t = i / sr
            val = 0.0
            for b in bursts:
                if t >= b:
                    bt = t - b
                    amp = math.exp(-bt * 30.0) * 0.4
                    val += (random.random() * 2 - 1) * amp
            buf[i] = int(128 + val * 127)
        return buf

    def _synth_tom(self, sr, freq, duration_ms=180):
        n = int(sr * duration_ms / 1000)
        buf = bytearray(n)
        for i in range(n):
            t = i / sr
            progress = i / n
            # Pitch drop
            f = freq * (0.5) ** progress
            amp = math.exp(-progress * 4.0)
            val = math.sin(2 * math.pi * f * t) * amp
            buf[i] = int(128 + val * 127)
        return buf

    def _synth_rim(self, sr, duration_ms=30):
        n = max(1, int(sr * duration_ms / 1000))
        buf = bytearray(n)
        for i in range(n):
            progress = i / n
            # Short noise burst
            noise = (random.random() * 2 - 1)
            amp = math.exp(-progress * 10.0)
            val = noise * amp
            buf[i] = int(128 + val * 127)
        return buf

    def _synth_cowbell(self, sr, duration_ms=100):
        n = int(sr * duration_ms / 1000)
        buf = bytearray(n)
        f1, f2 = 560.0, 845.0  # classic cowbell frequencies
        for i in range(n):
            t = i / sr
            progress = i / n
            amp = math.exp(-progress * 7.0)
            val = (math.sin(2 * math.pi * f1 * t) * 0.5 +
                   math.sin(2 * math.pi * f2 * t) * 0.5) * amp
            buf[i] = int(128 + val * 127)
        return buf

    def _synth_cymbal(self, sr, duration_ms=600):
        n = int(sr * duration_ms / 1000)
        buf = bytearray(n)
        for i in range(n):
            t = i / sr
            progress = i / n
            noise = (random.random() * 2 - 1)
            amp = math.exp(-progress * 3.0)
            val = noise * amp * 0.6
            buf[i] = int(128 + val * 127)
        return buf

    # ── Playback ───────────────────────────────────────────────────────────

    def trigger(self, voice_name):
        """Start playing a drum voice immediately."""
        buf = self._buffers.get(voice_name)
        if buf:
            self._play_buf = buf
            self._play_idx = 0

    def tick(self):
        """
        Call this frequently (in your main loop) to push the next
        sample to PWM. This is a cooperative playback — not interrupt-driven.
        For better timing, use a Timer IRQ in production.
        """
        if self._play_buf is None:
            return

        # Push one sample per tick
        # In a real app with a fast loop, this is fine.
        # For timing-critical stuff, use machine.Timer.
        if self._play_idx < len(self._play_buf):
            sample = self._play_buf[self._play_idx]
            # Convert 8-bit to 16-bit duty
            duty = int(sample * 65535 / 255)
            self.pwm.duty_u16(duty)
            self._play_idx += 1
        else:
            # Done — back to silence
            self.pwm.duty_u16(32768)
            self._play_buf = None
            self._play_idx = 0

    def is_playing(self):
        return self._play_buf is not None

    def stop(self):
        self._play_buf = None
        self._play_idx = 0
        self.pwm.duty_u16(32768)

    def deinit(self):
        self.stop()
        self.pwm.deinit()


# ════════════════════════════════════════════════════════════════════════════
# MIDI Output (for external synths/drum machines)
# ════════════════════════════════════════════════════════════════════════════

class MIDIDrumOut:
    """
    Simple MIDI drum trigger over UART.
    Connect to a drum machine, sampler, or DAW via USB-MIDI interface.

    Standard MIDI drum channel = 10 (zero-indexed: 9).
    GM drum mapping (common assignments):
      36 = Kick, 38 = Snare, 42 = Closed Hat, 46 = Open Hat,
      39 = Clap, 41 = Low Tom, 47 = Mid Tom, 37 = Rim,
      56 = Cowbell, 49 = Crash Cymbal
    """

    def __init__(self, uart_id=0, tx_pin=16, baud=31250):
        from machine import UART
        self.uart = UART(uart_id, baudrate=baud, tx=Pin(tx_pin), rx=None)

    def note_on(self, note, velocity=100, channel=9):
        """Send MIDI Note On."""
        status = 0x90 | (channel & 0x0F)
        self.uart.write(bytes([status, note & 0x7F, velocity & 0x7F]))

    def note_off(self, note, velocity=0, channel=9):
        """Send MIDI Note Off."""
        status = 0x80 | (channel & 0x0F)
        self.uart.write(bytes([status, note & 0x7F, velocity & 0x7F]))

    def trigger(self, note, velocity=100, channel=9):
        """Fire a drum hit (note on + auto note off after short delay)."""
        self.note_on(note, velocity, channel)
        # In MIDI, drums are often one-shot; note off is optional but polite
        time.sleep_ms(10)
        self.note_off(note, 0, channel)

    # ── Preset drum map ────────────────────────────────────────────────────

    GM_MAP = {
        "kick":    36,
        "snare":   38,
        "hat":     42,
        "hat_open": 46,
        "clap":    39,
        "tom":     41,
        "tom_hi":  47,
        "rim":     37,
        "cowbell": 56,
        "cymbal":  49,
    }

    def trigger_named(self, name, velocity=100):
        """Trigger by name using GM drum map."""
        note = self.GM_MAP.get(name)
        if note is not None:
            self.trigger(note, velocity)


# ════════════════════════════════════════════════════════════════════════════
# Combined Sampler (chooses PWM or MIDI based on config)
# ════════════════════════════════════════════════════════════════════════════

class DrumSampler:
    """
    Unified drum sampler. Use PWM for standalone, MIDI for external gear,
    or both simultaneously.
    """

    def __init__(self, use_pwm=True, pwm_pin=20,
                 use_midi=False, midi_tx=16):
        self.use_pwm = use_pwm
        self.use_midi = use_midi

        if use_pwm:
            self.synth = DrumSynth(pwm_pin=pwm_pin)
        else:
            self.synth = None

        if use_midi:
            self.midi = MIDIDrumOut(tx_pin=midi_tx)
        else:
            self.midi = None

    def trigger(self, voice_name):
        """Trigger a drum voice by name."""
        if self.synth:
            self.synth.trigger(voice_name)
        if self.midi:
            self.midi.trigger_named(voice_name)

    def tick(self):
        """Cooperative audio tick. Call in main loop."""
        if self.synth:
            self.synth.tick()

    def deinit(self):
        if self.synth:
            self.synth.deinit()
