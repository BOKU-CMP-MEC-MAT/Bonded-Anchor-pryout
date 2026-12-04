#!/usr/bin/env python3
"""Coordinator: the calibration figure of the paper (figures/calibration_tests.pdf) from the results of all groups.

    python compare_calibration.py  configs/paper/GCDP_calibration_cube_s001.toml \
        configs/paper/GCDP_calibration_cylinder_s002.toml configs/paper/GCDP_calibration_tpb_s010.toml \
        --csv LDPM:cube:LDPM_cube.csv --csv LDPM:cylinder:LDPM_cylinder.csv --csv LDPM:tpb:LDPM_tpb.csv \
        --csv FEMDEM:cylinder:out/FEMDEM_CIMNE_calibration_cylinder_sigma_eps.csv ...

Each config (benchmark = "calibration", case = cube / cylinder / tpb) or standard CSV adds one curve to its panel;
the CSVs are the ones plot_force_displacement.py writes (strain_permille,stress_MPa or CMOD_mm,F_kN), given as
METHOD:CASE:path.
Layout, sketches, axes, experiments and colours are those of the paper (rr_style, rr_sketches).
Writes out/calibration_tests.pdf/.png."""
import argparse
import os

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

import rr_core as C
import rr_style as S
import rr_sketches

PANELS = ("cube", "cylinder", "tpb")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("configs", nargs="*")
    ap.add_argument("--csv", action="append", default=[], metavar="METHOD:CASE:PATH")
    ap.add_argument("--outdir", default="out")
    ap.add_argument("--name", default="calibration_tests")
    ap.add_argument("--no-tex", action="store_true")
    a = ap.parse_args()
    tex = S.apply_paper_style(False if a.no_tex else None)
    os.makedirs(a.outdir, exist_ok=True)

    curves = {b: [] for b in PANELS}                 # benchmark -> [(method, x, y)]
    for p in a.configs:
        cfg = C.load_config(p)
        if cfg["benchmark"] != "calibration" or cfg["case"] not in PANELS:
            raise SystemExit(f"{p}: needs benchmark = \"calibration\" and case one of {PANELS}")
        f = C.read_force(cfg)
        curves[cfg["case"]].append((cfg["method"], f["x"], f["y"], C.method_color(cfg)))
    for item in a.csv:
        method, bm, path = item.split(":", 2)
        if bm not in PANELS:
            raise SystemExit(f"--csv {item}: case must be one of {PANELS}")
        d = np.loadtxt(path, delimiter=",", skiprows=1)
        curves[bm].append((method, d[:, 0], d[:, 1], S.METHODS.get(method, {}).get("color", "#555555")))
    order = list(S.METHODS)
    for bm in PANELS:                                 # same layer order in every panel: GCDP, LDPM, DCI, FEM-DEM
        curves[bm].sort(key=lambda c: order.index(c[0]) if c[0] in order else len(order))

    fig, axes = plt.subplots(2, 3, figsize=(S.TEXT_WIDTH_IN, 4.0),
                             gridspec_kw={"height_ratios": [0.85, 1.5], "width_ratios": [1, 1, 1.45]})
    panel_titles = rr_sketches.draw_specimens(axes[0])
    for ax, bm in zip(axes[1], PANELS):
        spec = S.BENCHMARKS["calibration"]["cases"][bm]
        cv = S.CURVES[spec["curve"]]
        C.draw_experiment(ax, spec, "curves")
        for method, x, y, col in curves[bm]:
            ax.plot(x, y, color=col, lw=1.6, label=S.METHOD_LABELS.get(method, method))
            i = int(np.argmax(y))
            print(f"{bm:9s} {method:7s} peak {y[i]:.2f} {cv['yunit']} at {x[i]:.3f}")
        C.draw_experiment(ax, spec, "lines")
        ax.set_xlim(*spec["xlim"]); ax.set_ylim(*spec["ylim"])
        ax.set_xlabel(cv["xlabel"] if tex else cv.get("xlabel_mathtext", cv["xlabel"]))
        ax.set_ylabel(cv["ylabel"])
        ex = C.experiment(spec)
        print(f"{bm:9s} experiment dashed line (mean of the test peaks) {ex['peak']:.2f} {cv['yunit']}, peaks {np.round(ex['peaks'], 2)}")

    present = [m for m in order if any(c[0] == m for bm in PANELS for c in curves[bm])]
    present += sorted({c[0] for bm in PANELS for c in curves[bm]} - set(present))
    handles = [Line2D([], [], color="gray", alpha=0.6, lw=1.0, label="Tests"),
               Line2D([], [], color=S.C_EXP, lw=2.6, label="Mean")]
    handles += [Line2D([], [], color=S.METHODS.get(m, {}).get("color", "#555555"), lw=1.6,
                       label=S.METHOD_LABELS.get(m, m)) for m in present]
    RIGHT = 0.875
    fig.tight_layout(rect=(0, 0, RIGHT, 1))
    for ax, title in panel_titles:                    # common title height, centred over the cell
        pos = ax.get_position(original=True)
        fig.text(pos.x0 + pos.width / 2, pos.y1 + 0.004, r"\textbf{" + title + "}" if tex else title,
                 ha="center", va="bottom", fontweight=None if tex else "bold")
    row = axes[1, 2].get_position()
    S.legend_right(fig, handles, right=RIGHT, y=(row.y0 + row.y1) / 2)
    stem = os.path.join(a.outdir, a.name)
    fig.savefig(stem + ".pdf", bbox_inches="tight")
    fig.savefig(stem + ".png", dpi=300, bbox_inches="tight")
    print(f"wrote {stem}.pdf/.png")


if __name__ == "__main__":
    main()
