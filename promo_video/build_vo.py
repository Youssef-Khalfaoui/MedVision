#!/usr/bin/env python3
"""Assemble the voiceover track: 7 clips + 0.6s gaps + 0.5s lead, padded to 55.5s."""
import subprocess, wave, numpy as np, os

FF = '/tmp/venv/lib/python3.11/site-packages/imageio_ffmpeg/binaries/ffmpeg-linux-x86_64-v9.0.2'
SR = 44100
CLIPS = [f'promo_video/audio/vo_s{i}.mp3' for i in range(7)]
GAP = 0.6
LEAD = 0.5
TOTAL = 55.5

def decode(path):
    out = subprocess.run([FF, '-loglevel', 'error', '-i', path, '-f', 's16le',
                          '-acodec', 'pcm_s16le', '-ac', '1', '-ar', str(SR), '-'],
                         capture_output=True)
    return np.frombuffer(out.stdout, np.int16).astype(np.float32) / 32768.0

total_n = int(TOTAL * SR)
track = np.zeros(total_n, np.float32)
pos = int(LEAD * SR)
for c in CLIPS:
    a = decode(c)
    end = min(pos + len(a), total_n)
    track[pos:end] = a[:end - pos]
    pos += len(a) + int(GAP * SR)
print('vo ends at %.2fs' % (pos / SR - GAP))

# gentle duck of nothing; normalize peak to 0.85
peak = np.abs(track).max()
track *= (0.85 / peak)
pcm = (np.clip(track, -1, 1) * 32767).astype(np.int16)
with wave.open('promo_video/audio/vo.wav', 'wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes(pcm.tobytes())
print('vo.wav written, %ds' % TOTAL)
