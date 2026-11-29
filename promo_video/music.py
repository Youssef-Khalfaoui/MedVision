#!/usr/bin/env python3
"""Synthesize the ambient electronic music bed for the MedVision promo (55.5s)."""
import numpy as np
import wave

SR = 44100
DUR = 55.5
N = int(SR * DUR)
t_axis = np.arange(N) / SR

# ---- harmony: 12 slots of 4.625s
SLOT = 4.625
# chords: (root_hz, [pad tones], [arp tones])
Am = (110.0,   [220.0, 261.63, 329.63], [220.0, 261.63, 329.63, 440.0])
F  = (87.31,   [174.61, 220.0, 261.63], [174.61, 220.0, 261.63, 349.23])
C  = (65.41,   [196.0, 261.63, 329.63], [196.0, 261.63, 329.63, 392.0])
G  = (98.0,    [196.0, 246.94, 293.66], [196.0, 246.94, 293.66, 392.0])
PROG = [Am, F, C, G, Am, F, C, G, F, G, Am, Am]

L = np.zeros(N, np.float64)
Rch = np.zeros(N, np.float64)

def slot_bounds(i):
    return int(i * SLOT * SR), int(min((i + 1) * SLOT * SR + 0.8 * SR, N))  # overlap release

# ---- pad: detuned saw-ish additive, soft
def saw_note(f, n, detune_cents):
    tt = np.arange(n) / SR
    out = np.zeros(n)
    fdet = f * 2 ** (detune_cents / 1200.0)
    for k in range(1, 13):
        amp = 1.0 / k ** 1.35
        # gentle lowpass rolloff with harmonic index
        out += amp * np.sin(2 * np.pi * f * k * tt)
        out += amp * 0.8 * np.sin(2 * np.pi * fdet * k * tt + 0.7)
    out /= 12.0
    return out

for i, (root, tones, _) in enumerate(PROG):
    s0, s1 = slot_bounds(i)
    n = s1 - s0
    env = np.ones(n)
    a = int(0.8 * SR); r = int(1.2 * SR)
    env[:a] = np.linspace(0, 1, a) ** 2
    env[-r:] *= np.linspace(1, 0, r) ** 1.5
    for ti, f in enumerate(tones):
        vol = 0.10 if ti == 0 else 0.075
        L[s0:s1] += saw_note(f, n, -6 + ti * 3) * env * vol * np.array([1.0])
        Rch[s0:s1] += saw_note(f, n, 6 - ti * 3) * env * vol
    # sub bass: root sine + slight octave
    tt = np.arange(n) / SR
    bass = np.sin(2 * np.pi * root * tt) * 0.85 + 0.12 * np.sin(2 * np.pi * root * 2 * tt)
    L[s0:s1] += bass * env * 0.30
    Rch[s0:s1] += bass * env * 0.30

# ---- arp: 8th-note plucks
def pluck(f, dur, vel):
    n = int(dur * SR)
    tt = np.arange(n) / SR
    env = np.exp(-tt * 7.5) * np.minimum(1.0, tt * 400)
    s = np.sin(2 * np.pi * f * tt) + 0.35 * np.sin(2 * np.pi * f * 2 * tt) + 0.12 * np.sin(2 * np.pi * f * 3.01 * tt)
    return s * env * vel * 0.11

ARP_PAT = [0, 1, 2, 3, 2, 1, 3, 1]
for i, (_, _, arp) in enumerate(PROG):
    eigh = SLOT / 8
    for k, idx in enumerate(ARP_PAT):
        vel = 0.9 if k % 4 == 0 else 0.55
        if i >= 10: vel *= 0.7  # soften outro
        note = pluck(arp[idx], 0.5, vel)
        s0 = int((i * SLOT + k * eigh) * SR)
        s1 = min(s0 + len(note), N)
        if k % 2 == 0:
            L[s0:s1] += note[:s1 - s0] * 0.9; Rch[s0:s1] += note[:s1 - s0] * 0.5
        else:
            L[s0:s1] += note[:s1 - s0] * 0.5; Rch[s0:s1] += note[:s1 - s0] * 0.9

# ---- soft kick every 2 beats (skip outro)
beat = SLOT / 8
for i in range(11):
    for b in range(4):  # 4 thumps per slot (every 2 eighths)
        s0 = int((i * SLOT + b * 2 * beat) * SR)
        n = int(0.28 * SR)
        if s0 + n > N: continue
        tt = np.arange(n) / SR
        kick = np.sin(2 * np.pi * (52 * np.exp(-tt * 2.2)) * tt) * np.exp(-tt * 14) * 0.5
        L[s0:s0+n] += kick; Rch[s0:s0+n] += kick

# ---- hats: offbeat, very quiet
rng = np.random.default_rng(7)
for i in range(11):
    for k in range(8):
        if k % 2 == 1:
            s0 = int((i * SLOT + k * beat) * SR)
            n = int(0.05 * SR)
            if s0 + n > N: continue
            h = rng.standard_normal(n) * np.exp(-np.arange(n) / SR * 90) * 0.028
            L[s0:s0+n] += h * 0.8; Rch[s0:s0+n] += h

# ---- riser into the reveal (3.2 -> 6.5)
r0, r1 = int(3.2 * SR), int(6.5 * SR)
n = r1 - r0
tt = np.arange(n) / SR
ris_env = (tt / (n / SR)) ** 2.4
noise = rng.standard_normal(n)
# crude bandpass via cumulative smoothing difference
sm = np.convolve(noise, np.ones(220) / 220, mode='same')
bp = noise - sm
sweep_f = 180 + 620 * ris_env
sweep = np.sin(2 * np.pi * np.cumsum(sweep_f) / SR) * 0.5
ris = (bp * 0.5 + sweep) * ris_env * 0.10
L[r0:r1] += ris; Rch[r0:r1] += ris * 0.9

# ---- impacts at 6.5 (reveal) and 46.5 (outro)
for tt0, vol in [(6.5, 1.0), (46.5, 0.85)]:
    s0 = int(tt0 * SR); n = int(1.1 * SR)
    if s0 + n > N: n = N - s0
    tt = np.arange(n) / SR
    imp = np.sin(2 * np.pi * (48 * np.exp(-tt * 1.8)) * tt) * np.exp(-tt * 3.2) * 0.65 * vol
    imp += rng.standard_normal(n) * np.exp(-tt * 26) * 0.12 * vol
    L[s0:s0+n] += imp; Rch[s0:s0+n] += imp

# ---- global fades
fade_in = int(0.6 * SR)
L[:fade_in] *= np.linspace(0, 1, fade_in)
Rch[:fade_in] *= np.linspace(0, 1, fade_in)
fade_out = int(1.6 * SR)
L[-fade_out:] *= np.linspace(1, 0, fade_out) ** 1.2
Rch[-fade_out:] *= np.linspace(1, 0, fade_out) ** 1.2

# ---- master
for ch in (L, Rch):
    ch[:] = np.tanh(ch * 1.4) * 0.9
peak = max(np.abs(L).max(), np.abs(Rch).max())
scale = 0.55 / peak
L *= scale; Rch *= scale

stereo = np.empty(N * 2, np.float32)
stereo[0::2] = L.astype(np.float32)
stereo[1::2] = Rch.astype(np.float32)
pcm = (np.clip(stereo, -1, 1) * 32767).astype(np.int16)

import os
os.makedirs('/home/user/MedVision/promo_video/audio', exist_ok=True)
with wave.open('/home/user/MedVision/promo_video/audio/music.wav', 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes(pcm.tobytes())
print('music.wav written:', round(DUR, 1), 's, peak', round(float(peak * scale), 3))
