"""
main.py — Entry point for Pico RGB Keypad Drum Pad

Boots into PLAY mode automatically. Use the keypad to jam,
or hold keys on boot to enter specific modes.

Boot key combos:
  Key 0 held on boot → RECORD mode
  Key 4 held on boot → STEP edit mode
  Key 8 held on boot → SELECT (load pattern)
  Key 12 held on boot → SETTINGS mode
  No key held → PLAY mode
"""

import time
from drumpad import DrumPad

print("=" * 40)
print("  🥁 Pico RGB Keypad Drum Pad")
print("  Synth + Sequencer + Visual Feedback")
print("=" * 40)

# ── Boot mode detection ──────────────────────────────────────────────────
# Briefly scan keys to see if any are held during boot

pad = DrumPad()

# Quick scan to detect held keys at boot
time.sleep_ms(50)
held_keys = []
for _ in range(3):
    pressed = pad.keypad.scan()
    for k in range(16):
        if pad.keypad.pressed(k):
            held_keys.append(k)
    time.sleep_ms(20)

# Dedupe and pick the first held key
boot_mode = None
if held_keys:
    first_key = min(set(held_keys))
    mode_map = {0: "record", 4: "step", 8: "select", 12: "settings"}
    boot_mode = mode_map.get(first_key)

if boot_mode:
    print(f"Boot mode: {boot_mode.upper()} (key {first_key} held)")
    pad.set_mode(boot_mode)
else:
    print("Boot mode: PLAY")
    pad.seq.play()  # start sequencer immediately in play mode

# ── Main loop ──────────────────────────────────────────────────────────────

print("Running. Press Ctrl+C to stop.")
print("")
print("Mode guide:")
print("  PLAY     — tap pads to trigger drums")
print("  RECORD   — tap pads to quantize into pattern")
print("  STEP     — edit pattern step-by-step")
print("  SELECT   — load saved patterns")
print("  SETTINGS — adjust BPM, brightness, save/load")
print("")

try:
    while True:
        pad.tick()
        # Small yield to prevent 100% CPU lock on desktop sim
        # On real Pico this is fine; the loop naturally runs fast.
        # time.sleep_us(100)  # uncomment if needed for stability

except KeyboardInterrupt:
    print("\nShutting down...")
    pad.deinit()
    print("Done.")
