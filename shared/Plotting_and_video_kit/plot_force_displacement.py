#!/usr/bin/env python3
"""Force-displacement curve in the paper style + the standard CSV for the coordinator.

    python plot_force_displacement.py my_config.toml                 # one config
    python plot_force_displacement.py cfg_c1_50.toml cfg_c1_100.toml cfg_c1_150.toml   # several cases, one panel each

Writes into out/:
    <method>_<group>_<bm>_<case>_Fu.csv   columns u_mm, F_kN (total load, x 2 for half models already applied)
    <method>_<group>_<bm>_Fu.pdf/.png     paper style (Computer Modern, 9 pt, drawn at final size, common legend below)
The CSV is what the coordinator merges into the comparison figures -- please always send it together with the plots."""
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
    S.apply_paper_style(False if a.no_tex else None)
    os.makedirs(a.outdir, exist_ok=True)

    cfgs = [C.load_config(p) for p in a.configs]
    n = len(cfgs)
    w = S.TEXT_WIDTH_IN if n > 1 else S.COLUMN_WIDTH_IN + 0.6
    fig, axes = plt.subplots(1, n, figsize=(w, 2.5 if n > 1 else 3.2), squeeze=False)
    letters = "abcdefgh"
    for k, (cfg, ax) in enumerate(zip(cfgs, axes[0])):
        spec = C.case_spec(cfg)
        f = C.read_force(cfg)
        if f is None:
            raise SystemExit(f"{cfg['case']}: config has no [force] section")
        csv = os.path.join(a.outdir, f"{C.out_stem(cfg)}_Fu.csv")
        np.savetxt(csv, np.column_stack([f["u"], f["F"]]), delimiter=",", header="u_mm,F_kN", comments="", fmt="%.6g")
        print("wrote", csv, f"(F_max = {f['F'].max():.2f} kN at u = {f['u'][np.argmax(f['F'])]:.3f} mm)")
        e = spec["exp"]
        ax.axhspan(e["mean"] - e["std"], e["mean"] + e["std"], **S.EXP_BAND)
        ax.axhline(e["mean"], **S.EXP_MEAN)
        ax.plot(f["u"], f["F"], color=C.method_color(cfg))
        ax.set_xlim(0, max(spec["u_end"], float(np.nanmax(f["u"]))))
        ax.set_ylim(0, 1.15 * max(f["F"].max(), e["mean"] + e["std"]))
        ax.set_xlabel(r"$u_x$ [mm]")
        if k == 0:
            ax.set_ylabel(r"$F$ [kN]")
        t = spec["short"].replace("c1 = ", r"$c_1$ = ").replace("hef = ", r"$h_{\mathrm{ef}}$ = ")
        ax.set_title(f"({letters[k]}) {t}" if n > 1 else t)
    c0 = cfgs[0]
    handles = [Line2D([], [], color=C.method_color(c0), label=f"{c0['method']} ({c0['group']})"),
               Line2D([], [], **S.EXP_MEAN, label="experiment, mean"),
               Patch(**{k: v for k, v in S.EXP_BAND.items() if k != "lw"}, label=r"experiment, $\pm 1$ std")]
    S.legend_below(fig, handles, ncol=3 if n > 1 else 1)            # one column for a single (narrow) panel
    fig.tight_layout(rect=(0, 0.13 if n > 1 else 0.27, 1, 1))
    stem = os.path.join(a.outdir, f"{c0['method']}_{C.out_stem(c0).split('_')[1]}_{c0['benchmark']}_Fu")
    for ext in ("pdf", "png"):
        fig.savefig(f"{stem}.{ext}")
    print(f"wrote {stem}.pdf/.png")


if __name__ == "__main__":
    main()
