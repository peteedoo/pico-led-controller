# 🥁 Pico RGB Keypad Drum Pad

A **standalone DJ drum machine** for the **Raspberry Pi Pico** + **RGB Keypad** (Pimoroni Pico RGB Keypad Base or compatible 4×4 button + APA102 LED matrix).

Built for Pete's homelab — synthesizes drum sounds on the fly, sequences 16-step patterns, and lights up with color-coded visual feedback. No samples, no SD card, no external synth required.

---

## Hardware

### Required
- **Raspberry Pi Pico** (or Pico W)
- **Pimoroni Pico RGB Keypad Base** (4×4 buttons + 16 APA102 RGB LEDs)
  - Or: custom 4×4 button matrix + 16 APA102 LEDs

### Optional
- **PWM audio output** for built-in drum synthesis
  - Pico GPIO 20 → 220Ω resistor → 10µF cap → audio jack tip
  - Pico GND → audio jack sleeve
  - Add a 100Ω + 100nF low-pass filter for cleaner sound
- **MIDI output** to external drum machine/sampler
  - Pico UART TX (GP16) → 5-pin DIN MIDI jack (with optocoupler circuit)
  - Or: USB-MIDI interface via UART

### Wiring (Pimoroni Keypad Base)
The base is a HAT that plugs directly onto the Pico. No extra wiring needed.

If building custom:
```
APA102 DAT  → Pico GP15
APA102 CLK  → Pico GP14
Button rows → Pico GP0, GP1, GP2, GP3 (outputs)
Button cols → Pico GP4, GP5, GP6, GP7 (inputs, pull-down)
```

---

## Files

| File | Purpose |
|------|---------|
| `keypad.py` | 4×4 button matrix scanner + APA102 LED driver (PIO) |
| `sampler.py` | Algorithmic drum synthesizer (PWM audio) + MIDI output |
| `sequencer.py` | 16-step pattern recorder/looper with tap tempo |
| `drumpad.py` | Main application: modes, visuals, mute/solo, settings |
| `main.py` | Boot logic + main loop |

---

## Quick Start

1. **Install MicroPython** on Pico ([micropython.org/download/rp2-pico](https://micropython.org/download/?port=rp2-pico))
2. **Copy all `.py` files** to the Pico root filesystem (Thonny, `rshell`, `mpremote`)
3. **Unplug/replug** — boots into PLAY mode automatically
4. **Tap the keypad** — drums trigger instantly with color flashes

---

## Drum Layout (Default)

```
┌────────┬────────┬────────┬────────┐
│ KICK   │ SNARE  │ HAT    │ CLAP   │  ← Row 0
│   🔴   │   ⚪   │   🟡   │   🟠   │
├────────┼────────┼────────┼────────┤
│ TOM    │ TOM HI │ RIM    │ COWBELL│  ← Row 1
│   🔵   │   🔵   │   🩷   │   🟣   │
├────────┼────────┼────────┼────────┤
│ CYMBAL │ KICK   │ SNARE  │ HAT    │  ← Row 2
│   🟣   │   🔴   │   ⚪   │   🟡   │
├────────┼────────┼────────┼────────┤
│ CLAP   │ TOM    │ TOM HI │ RIM    │  ← Row 3
│   🟠   │   🔵   │   🔵   │   🩷   │
└────────┴────────┴────────┴────────┘
```

Each key is **color-coded** by drum type. The **sequencer step cursor** moves across the top row (steps 0-3), second row (4-7), etc.

---

## Modes

The drum pad has 5 modes. Switch between them at boot or via settings.

### PLAY Mode
- **Tap any key** → triggers that drum instantly
- **Sequencer runs in background** (if playing)
- **Visuals**: idle keys glow dimly in their drum color; current sequencer step pulses brighter; hit keys flash white

### RECORD Mode
- **Tap keys in time** → hits are **quantized** to the current sequencer step
- The pattern builds up as you play
- **Visuals**: all keys pulse red-tinted to show "recording"
- Hold **key 0** during boot to start in RECORD mode

### STEP Mode
- **Navigate**: sequencer step is the "cursor" (blinks white)
- **Tap a drum key** → toggles that drum **on/off** for the current step
- Edit patterns one step at a time with precision
- Hold **key 4** during boot to start in STEP mode

### SELECT Mode
- **Green keys** = saved patterns available
- **Tap a green key** → loads that pattern
- Hold **key 8** during boot to start in SELECT mode

### SETTINGS Mode
- **Key 0**: BPM -5
- **Key 1**: BPM +5
- **Key 2**: Tap tempo (tap repeatedly to set BPM)
- **Key 3**: Play / Pause
- **Key 7**: Save current pattern
- **Key 8**: List patterns
- **Key 9**: Clear pattern
- **Key 10**: Brightness down
- **Key 11**: Brightness up
- **Key 15**: Back to PLAY
- Hold **key 12** during boot to start in SETTINGS mode

---

## Synthesized Drum Sounds

All sounds are generated **algorithmically** in real-time using PWM DAC:

| Voice | Algorithm | Description |
|-------|-----------|-------------|
| **Kick** | Pitch-drop sine sweep | Deep, punchy |
| **Snare** | Noise burst + tonal body | Snappy, realistic |
| **Hi-Hat** | High-passed noise | Short, crisp |
| **Clap** | Multi-burst noise | Layered clap |
| **Tom** | Pitched sine with decay | Low tom |
| **Tom Hi** | Higher pitched tom | Rack tom |
| **Rim** | Short noise click | Rimshot |
| **Cowbell** | Two sine waves (560+845 Hz) | Classic cowbell |
| **Cymbal** | Long noise with slow decay | Crash/ride |

No audio files needed. Everything fits in RAM.

---

## Sequencer

- **16 steps** (4×4 grid)
- **16th note resolution**
- **BPM**: 20-300
- **Tap tempo** support
- **Pattern save/load** to Pico flash (`/patterns/`)
- **Mute / Solo** groups per voice
- **Looping** playback

### Serial Commands (USB REPL)

Connect to Pico via USB serial and type:

```python
>>> from drumpad import DrumPad
>>> pad = DrumPad()
>>> pad.seq.set_bpm(140)
>>> pad.seq.play()
>>> pad.seq.record(True)   # start recording
>>> pad.seq.save("my_beat")
>>> pad.seq.load("my_beat")
```

---

## MIDI Output

Send drum triggers to an external sampler or DAW:

```python
from sampler import DrumSampler
sampler = DrumSampler(use_pwm=False, use_midi=True, midi_tx=16)
# Now all pad hits send MIDI Note On over UART
```

Uses **General MIDI drum mapping** (channel 10):
- Kick = 36, Snare = 38, Hat = 42, Clap = 39, etc.

Wire: Pico GP16 (UART0 TX) → MIDI interface → your drum machine.

---

## Customization

### Change drum assignments
Edit `drumpad.py`:
```python
DEFAULT_ASSIGNMENTS = [
    "kick", "snare", "hat", "clap",
    "tom", "tom_hi", "rim", "cowbell",
    "cymbal", "kick", "snare", "hat",
    "clap", "tom", "tom_hi", "rim",
]
```

### Change colors
Edit `DRUM_COLORS` in `drumpad.py`:
```python
DRUM_COLORS = {
    "kick":    (255, 0, 0),    # red
    "snare":   (255, 255, 255), # white
    ...
}
```

### Add new drum sounds
Edit `sampler.py` — add a new `_synth_*` method and register it in `_generate_all()`. Use `noise`, `sin`, pitch envelopes, etc.

---

## Performance Notes

- The main loop runs **cooperatively** — no interrupts for audio (keeps it simple)
- For tighter timing, switch `sampler.tick()` to a `machine.Timer` IRQ
- 16-step sequencer at 140 BPM = ~10.7ms per step — easily handled by the RP2040
- APA102 LEDs update in ~1ms via PIO

---

## Future Ideas

- **Chaining patterns** (A-B-A-C song structure)
- **Swing/shuffle** timing
- **Effect sends** (reverb, delay via PWM manipulation)
- **SD card sample loading** ( WAV playback via I2S DAC)
- **USB MIDI** (using TinyUSB stack in C)
- **Sync** — clock input/output for syncing with other gear

---

Built for Pete's homelab. Turn it up.
