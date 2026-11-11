#!/usr/bin/env python3
"""Paper figure of the damage / crack pattern, in the standard look and with the standard camera.

    python render_figure.py my_config.toml                      # iso view, last step  -> <method>_<group>_<bm>_<case>_iso.png
    python render_figure.py my_config.toml --view top --step 57
    python render_figure.py my_config.toml --all-views

On a machine without display:  xvfb-run -a python render_figure.py ...   (or a VTK build with EGL/OSMesa)
The picture is cropped to the reference extent of the case (not to the data), so every group gets exactly the same
frame and pixel size. Send the PNG(s) as they are -- no rescaling, no annotation; labels are added in LaTeX."""
import argparse
import os

import numpy as np
from PIL import Image

import rr_core as C
import rr_style as S


def render(cfg, view, step, out):
    series = C.Series(C.select_results(cfg))
    k = series.index(step)
    print(f"{C.out_stem(cfg)}: step {k} of {len(series)} (time {series.times[k]:g}), view {view}")
    window = S.BENCHMARKS[cfg["benchmark"]]["window"]
    scene = C.Scene(cfg, window, view)
    scene.update(series.read(k))
    img = scene.screenshot()
    x0, y0, x1, y1 = scene.crop_box()
    Image.fromarray(np.asarray(img)[y0:y1, x0:x1]).save(out)
    scene.pl.close()
    print("wrote", out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config")
    ap.add_argument("--view", default="iso")
    ap.add_argument("--all-views", action="store_true")
    ap.add_argument("--step", type=int, default=None, help="result step (default: results.figure_step or last)")
    ap.add_argument("--outdir", default="out")
    a = ap.parse_args()
    cfg = C.load_config(a.config)
    os.makedirs(a.outdir, exist_ok=True)
    step = a.step if a.step is not None else int(cfg["results"].get("figure_step", -1))
    views = list(S.BENCHMARKS[cfg["benchmark"]]["views"]) if a.all_views else [a.view]
    for v in views:
        render(cfg, v, step, os.path.join(a.outdir, f"{C.out_stem(cfg)}_{v}.png"))


if __name__ == "__main__":
    main()
