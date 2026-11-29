#!/usr/bin/env python3
"""Re-audit the final promo MP4: edge clipping, scene coverage, spot-region checks."""
import subprocess, sys, glob, os
import numpy as np
from PIL import Image

FF = '/tmp/venv/lib/python3.11/site-packages/imageio_ffmpeg/binaries/ffmpeg-linux-x86_64-v9.0.2'
BG = np.array([10, 16, 30])
TMP = '/tmp/audit2'

def grab(t, out):
    subprocess.run([FF, '-y', '-loglevel', 'error', '-ss', str(t), '-i',
                    'promo_video/medvision_promo.mp4', '-frames:v', '1', out], check=True)

def main():
    os.makedirs(TMP, exist_ok=True)
    for f in glob.glob(TMP + '/*.png'): os.remove(f)
    times = [2.5, 9.5, 17.5, 17.85, 18.0, 18.15, 18.3, 19.9, 21, 27, 35.5, 36.5, 37.5,
             44.9, 45.5, 53.5, 54.5]
    for t in times:
        grab(t, f'{TMP}/{str(t).replace(".", "_")}.png')

    fails = 0
    print('--- edge audit (should be silent) ---')
    for p in sorted(glob.glob(TMP + '/*.png')):
        a = np.array(Image.open(p).convert('RGB')).astype(int)
        cont = np.abs(a - BG).sum(axis=2) > 90
        edges = cont[:, :4].any() or cont[:4].any() or cont[-4:].any()
        if edges:
            fails += 1
            print('EDGE CONTENT:', p.split('/')[-1])

    print('--- scene coverage (content %% per scene mid) ---')
    for t, label in [(2.5, 's0'), (9.5, 's1'), (21, 's2b'), (27, 's3'), (35.5, 's4'), (44.9, 's5'), (53.5, 's6')]:
        a = np.array(Image.open(f'{TMP}/{str(t).replace(".", "_")}.png').convert('RGB')).astype(int)
        cont = (np.abs(a - BG).sum(axis=2) > 90).mean() * 100
        flag = 'OK' if cont > 1 else 'LOW!'
        if cont <= 1: fails += 1
        print('%s @%ss: %.2f%% %s' % (label, t, cont, flag))

    print('--- s2 transition window (no beat overlap) ---')
    # title zone y180-420 and diagram zone should not coexist with cards content
    for t in [17.85, 18.0, 18.15, 18.3]:
        p = f'{TMP}/{str(t).replace(".", "_")}.png'
        a = np.array(Image.open(p).convert('RGB')).astype(int)
        dia = (a[400:600, 250:1650] > 150).mean() * 100   # beat A boxes/labels
        cards = (a[430:900, 130:950] > 60).mean() * 100   # beat B panels (mid-bright)
        print('t=%.2f diagram-zone=%.2f%% cards-zone=%.2f%%' % (t, dia, cards))

    print('--- s4 value spill strip (expect ~0) ---')
    for t in [35.5, 36.5, 37.5]:
        p = f'{TMP}/{str(t).replace(".", "_")}.png'
        a = np.array(Image.open(p).convert('RGB')).astype(int)
        spill = (a[470:800, 565:635] > 150).mean() * 100
        flag = 'OK' if spill < 0.02 else 'SPILL!'
        if spill >= 0.02: fails += 1
        print('t=%s spill=%.3f%% %s' % (t, spill, flag))

    print('FAILS:', fails)
    sys.exit(1 if fails else 0)

if __name__ == '__main__':
    main()
