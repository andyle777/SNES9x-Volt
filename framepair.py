"""framepair.py — VOLT perception brick #1 (basic): two frames, one image.

Captures frame A, runs an input batch, captures frame B, and stitches
them side by side into a single PNG. One image read shows Samus before
and after the move, so motion reads off a single look instead of two
separate screenshots.

Usage:
    python3 framepair.py <state> <buttons> <frames> <out.png>
    buttons: comma list of names (RIGHT, A, X, ...) or '-' for none.
"""
import os
import sys
import ctypes

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
from driver import LibretroCore, BUTTONS
from PIL import Image



def frame_img(core):
    w, h, rgb = core.frame_rgb()
    return Image.frombytes('RGB', (w, h), bytes(rgb))


def main():
    state, buttons, nframes, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
    # LibretroCore owns native resources; its context manager closes on
    # success and on failures during load, input, capture or PNG output.
    with LibretroCore(os.path.join(BASE, 'bin', 'snes9x_libretro.so'),
                      system_dir=BASE, save_dir=BASE) as core:
        core.lib.retro_get_memory_data.restype = ctypes.POINTER(ctypes.c_ubyte * 0x20000)
        core.load_game(os.path.join(BASE, 'roms', 'Super Metroid (Japan, USA) (En,Ja).sfc'))
        core.load_state(state)
        core.run_frames(20)
        a = frame_img(core)
        if buttons.strip() in ('', '-'):
            core.run_frames(nframes)
        else:
            core.hold([b.strip() for b in buttons.split(',')], nframes)
        core.run_frames(2)
        b = frame_img(core)
        w, h = a.size
        pair = Image.new('RGB', (w * 2 + 4, h), (255, 255, 0))
        pair.paste(a, (0, 0))
        pair.paste(b, (w + 4, 0))
        pair.save(out)
        print('saved', out, pair.size)


if __name__ == '__main__':
    main()
