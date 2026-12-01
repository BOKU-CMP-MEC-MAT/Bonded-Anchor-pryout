#!/usr/bin/env python3
"""Load-displacement (anchors) or calibration curves in the paper style + the standard CSV for the coordinator.

    python plot_force_displacement.py my_config.toml                 # one config
    python plot_force_displacement.py cfg_c1_50.toml cfg_c1_100.toml cfg_c1_150.toml   # several cases, one panel each
    python plot_force_displacement.py cfg_cube.toml cfg_cylinder.toml cfg_tpb.toml      # the calibration tests

Writes into out/:
    <method>_<group>_<bm>_<case>_<curve>.csv   edge/pryout: u_mm,F_kN (total load, x 2 for half models applied)
                                               cube/cylinder: strain_permille,stress_MPa;  tpb: CMOD_mm,F_kN
    <method>_<group>_<bm>_<curve>.pdf/.png     paper style (Computer Modern, 9 pt, drawn at final size)
The CSV is what the coordinator merges into the comparison figures (compare_calibration.py for the calibration
tests) -- please always send it together with the plots."""
import argparse
import os

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

import rr_core as C
import rr_style as S


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("configs", nargs="+")
    ap.add_argument("--outdir", default="out")
    ap.add_argument("--no-tex", action="store_true", help="do not use LaTeX even if installed")
    a = ap.parse_args()
    tex = S.apply_paper_style(False if a.no_tex else None)
    os.makedirs(a.outdir, exist_ok=True)

    cfgs = [C.load_config(p) for p in a.configs]
    n = len(cfgs)
    w = S.TEXT_WIDTH_IN if n > 1 else S.COLUMN_WIDTH_IN + 0.6
    fig, axes = plt.subplots(1, n, figsize=(w, 2.5 if n > 1 else 3.2), squeeze=False)
    letters = "abcdefgh"
    kinds = [C.curve_kind(c) for c in cfgs]
    for k, (cfg, ax) in enumerate(zip(cfgs, axes[0])):
        spec = C.case_spec(cfg)
        cv = S.CURVES[kinds[k]]
        f = C.read_force(cfg)
        if f is None:
            raise SystemExit(f"{cfg['case']}: config has no [force] section")
        csv = os.path.join(a.outdir, f"{C.out_stem(cfg)}_{cv['suffix']}.csv")
        np.savetxt(csv, np.column_stack([f["x"], f["y"]]), delimiter=",", header=cv["csv"], comments="", fmt="%.6g")
        i = int(np.argmax(f["y"]))
        print("wrote", csv, f"(peak {f['y'][i]:.2f} {cv['yunit']} at x = {f['x'][i]:.4g})")
        C.draw_experiment(ax, spec, "curves")
        ax.plot(f["x"], f["y"], color=C.method_color(cfg))
        C.draw_experiment(ax, spec, "lines")
        if spec.get("kind") == "specimen":           # fixed axes of the paper figure
            ax.set_xlim(*spec["xlim"]); ax.set_ylim(*spec["ylim"])
        else:
            e = spec["exp"]
            ax.set_xlim(0, max(spec["u_end"], float(np.nanmax(f["x"]))))
            ax.set_ylim(0, 1.15 * max(f["y"].max(), e["mean"] + e["std"]))
        ax.set_xlabel(cv["xlabel"] if tex else cv.get("xlabel_mathtext", cv["xlabel"]))
        if k == 0 or kinds[k] != kinds[k - 1] or spec.get("kind") == "specimen":
            ax.set_ylabel(cv["ylabel"])
        t = spec["short"].replace("c1 = ", r"$c_1$ = ").replace("hef = ", r"$h_{\mathrm{ef}}$ = ")
        ax.set_title(f"({letters[k]}) {t}" if n > 1 else t)
    c0 = cfgs[0]
    handles = [Line2D([], [], color=C.method_color(c0), label=f"{c0['method']} ({c0['group']})")]
    if all(C.case_spec(c).get("kind") != "specimen" for c in cfgs):
        handles += [Line2D([], [], **S.EXP_MEAN, label="experiment, mean"),
                    Patch(**{k: v for k, v in S.EXP_BAND.items() if k != "lw"}, label=r"experiment, $\pm 1$ std")]
    else:
        handles += [Line2D([], [], **dict(S.EXP_TESTS["compression"], alpha=0.6), label="Tests"),
                    Line2D([], [], **S.EXP_MEAN_CURVE, label="Mean"),
                    Line2D([], [], **S.EXP_PEAK_LINE, label="mean peak")]
    S.legend_below(fig, handles, ncol=len(handles) if n > 1 else 1)  # one column for a single (narrow) panel
    fig.tight_layout(rect=(0, 0.13 if n > 1 else 0.27, 1, 1))
    bms = "_".join(dict.fromkeys(c["benchmark"] for c in cfgs))
    suf = "_".join(dict.fromkeys(S.CURVES[k]["suffix"] for k in kinds))
    stem = os.path.join(a.outdir, f"{c0['method']}_{C.out_stem(c0).split('_')[1]}_{bms}_{suf}")
    for ext in ("pdf", "png"):
        fig.savefig(f"{stem}.{ext}")
    print(f"wrote {stem}.pdf/.png")


if __name__ == "__main__":
    main()
