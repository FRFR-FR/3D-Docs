#!/usr/bin/env python3
"""Create an original 20-second phonk-inspired instrumental using only Python's stdlib."""
import math
import random
import wave
import struct
import os

RATE = 44100
DURATION = 20.0
BPM = 140.0
BEAT = 60.0 / BPM
COUNT = int(RATE * DURATION)
random.seed(20261206)
mix = [0.0] * COUNT

def add_event(start, length, fn, gain=1.0):
    first = max(0, int(start * RATE))
    last = min(COUNT, int((start + length) * RATE))
    for i in range(first, last):
        t = (i / RATE) - start
        mix[i] += gain * fn(t)

def kick(t):
    env = math.exp(-18.0 * t)
    phase = 2.0 * math.pi * (92.0 * t - 30.0 * t * t)
    click = 0.18 * math.exp(-180.0 * t) * math.sin(2.0 * math.pi * 1800.0 * t)
    return (math.sin(phase) * env + click) * 1.15

def clap(t, seed):
    phase = (seed % 17) * 0.13
    noise = (math.sin(2.0 * math.pi * 1730.0 * t + phase)
             + 0.55 * math.sin(2.0 * math.pi * 2910.0 * t + phase * 1.7))
    env = math.exp(-28.0 * t) * (0.65 + 0.35 * math.sin(2.0 * math.pi * 17.0 * t) ** 2)
    snap = math.sin(2.0 * math.pi * 190.0 * t) * math.exp(-34.0 * t) * 0.24
    return noise * env * 0.34 + snap

def hat(t, seed, open_hat=False):
    phase = (seed % 23) * 0.09
    decay = 10.0 if open_hat else 85.0
    metallic = (math.sin(2.0 * math.pi * 7400.0 * t + phase)
                + 0.6 * math.sin(2.0 * math.pi * 9300.0 * t + phase * 1.4)
                + 0.35 * math.sin(2.0 * math.pi * 12100.0 * t + phase * 2.1))
    return metallic * math.exp(-decay * t)

def bell(t, note):
    env = math.exp(-5.8 * t)
    a = math.sin(2.0 * math.pi * note * t)
    b = 0.43 * math.sin(2.0 * math.pi * note * 1.48 * t + 0.2)
    c = 0.18 * math.sin(2.0 * math.pi * note * 2.08 * t + 0.7)
    return (a + b + c) * env

def bass(t, note):
    env = math.exp(-5.0 * t)
    wobble = 1.0 + 0.06 * math.sin(2.0 * math.pi * 6.0 * t)
    return math.sin(2.0 * math.pi * note * t * wobble) * env

kick_offsets = [0.0, 1.25, 2.0, 3.25]
clap_offsets = [1.0, 3.0]
bell_notes = [659.25, 783.99, 587.33, 698.46, 523.25, 659.25, 880.0, 783.99]
bass_notes = [55.0, 55.0, 65.41, 58.27, 55.0, 73.42, 65.41, 58.27]
bars = int(math.ceil(DURATION / (BEAT * 4)))

for bar in range(bars):
    bar_start = bar * BEAT * 4
    if bar_start >= DURATION:
        break
    for offset in kick_offsets:
        start = bar_start + offset * BEAT
        if start < DURATION:
            add_event(start, 0.22, kick, 0.88)
            add_event(start, 0.42, lambda t, note=bass_notes[bar % len(bass_notes)]: bass(t, note), 0.32)
    for offset in clap_offsets:
        start = bar_start + offset * BEAT
        if start < DURATION:
            add_event(start, 0.18, lambda t, seed=bar * 17 + int(offset * 10): clap(t, seed), 0.50)
    for eighth in range(8):
        start = bar_start + eighth * (BEAT / 2)
        if start < DURATION:
            open_hat = eighth in (3, 7)
            add_event(start, 0.10 if open_hat else 0.045,
                      lambda t, seed=bar * 101 + eighth, op=open_hat: hat(t, seed, op),
                      0.18 if open_hat else 0.12)
    for j, offset in enumerate((0.5, 1.5, 2.5, 3.5)):
        start = bar_start + offset * BEAT
        if start < DURATION:
            note = bell_notes[(bar * 2 + j) % len(bell_notes)]
            add_event(start, 0.20, lambda t, n=note: bell(t, n), 0.16)

# Short ramp-in/out keeps the loop clean at the exact 20-second edit boundary.
for i in range(COUNT):
    t = i / RATE
    fade_in = min(1.0, t / 0.12)
    fade_out = min(1.0, (DURATION - t) / 0.45)
    v = math.tanh(mix[i] * 1.9) * 0.82 * min(fade_in, fade_out)
    sample = max(-32767, min(32767, int(v * 32767)))
    mix[i] = sample

out_dir = os.environ.get("OUTPUT_DIR", "output/stykanimate_20s_three_character")
os.makedirs(out_dir, exist_ok=True)
out_path = os.path.join(out_dir, "original_brazilian_phonk_beat.wav")
with wave.open(out_path, "wb") as wav:
    wav.setnchannels(1)
    wav.setsampwidth(2)
    wav.setframerate(RATE)
    wav.writeframes(b"".join(struct.pack("<h", int(v)) for v in mix))
print(f"Created {out_path}: {DURATION:.2f}s, {BPM:.0f} BPM, {RATE} Hz")
