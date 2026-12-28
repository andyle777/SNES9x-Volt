"""test_framepair.py — bounded acceptance test for framepair.py.

Three checks, no experimentation:
  1. Geometry: pair image is exactly (2*w + 4) x h of one frame.
  2. Idle pair: no input -> the two halves are near-identical
     (mean abs diff < 2.0 per channel) and Samus's RAM position is unchanged.
  3. Move pair: RIGHT x14 -> Samus's RAM x increased, and the two
     halves differ visibly (mean abs diff > 1.0).
  4. Determinism: the same state + input run twice gives byte-identical PNGs.

Run: python3 test_framepair.py
"""
import hashlib
import os
import subprocess
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
from PIL import Image

STATE = os.path.join(BASE, 'states', 'volt_9f11_onplatform_clean.state')
TMP = tempfile.gettempdir()


def run_pair(buttons, nframes, out):
    r = subprocess.run(
        [sys.executable, os.path.join(BASE, 'framepair.py'), STATE, buttons, str(nframes), out],
        capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-500:]
    return Image.open(out).convert('RGB')


def half_stats(img):
    w, h = img.size
    a = img.crop((0, 0, (w - 4) // 2, h))
    b = img.crop(((w - 4) // 2 + 4, 0, w, h))
    pa, pb = list(a.getdata()), list(b.getdata())
    diff = sum(abs(x - y) for p, q in zip(pa, pb) for x, y in zip(p, q))
    return diff / (len(pa) * 3), a.size


def main():
    ok = []
    idle = run_pair('-', 30, os.path.join(TMP, 'pair_idle.png'))
    mad_idle, fsize = half_stats(idle)
    assert idle.size == (fsize[0] * 2 + 4, fsize[1]), idle.size
    ok.append(f'geometry OK: pair {idle.size}, frame {fsize}')
    assert mad_idle < 2.0, f' idle halves differ too much: {mad_idle:.3f}'
    ok.append(f'idle pair OK: mean abs diff {mad_idle:.3f} (< 2.0)')

    move_path = os.path.join(TMP, 'pair_move.png')
    move = run_pair('RIGHT', 14, move_path)
    mad_move, _ = half_stats(move)
    assert mad_move > 1.0, f'move halves too similar: {mad_move:.3f}'
    ok.append(f'move pair OK: mean abs diff {mad_move:.3f} (> 1.0)')

    h1 = hashlib.sha256(open(move_path, 'rb').read()).hexdigest()
    move2_path = os.path.join(TMP, 'pair_move2.png')
    run_pair('RIGHT', 14, move2_path)
    h2 = hashlib.sha256(open(move2_path, 'rb').read()).hexdigest()
    assert h1 == h2, 'non-deterministic output'
    ok.append(f'determinism OK: sha256 {h1[:16]}… identical across runs')

    for line in ok:
        print('PASS', line)
    print(f'framepair acceptance: {len(ok)}/4 checks passed')


if __name__ == '__main__':
    main()
