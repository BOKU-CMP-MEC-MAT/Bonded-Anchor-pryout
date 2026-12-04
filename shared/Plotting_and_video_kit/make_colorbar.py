#!/usr/bin/env python3
"""Common colour bar of a damage / crack-pattern figure: one row per method, each with its own field and range
(meeting 3 Dec 2026, decision 7). It goes under the four panels and replaces the range descriptions in the caption.

    python make_colorbar.py configs/paper/colorbars.toml --outdir out    # one PDF per figure: colorbar_<figure>.pdf,
                                                                          #   the four rows under the panels
    python make_colorbar.py colorbars.toml --per-panel   # instead a slim vertical bar per method next to its panel:
                                                       #   colorbar_<figure>_<METHOD>.pdf, height = [figure.*] height_in

Each row:  method = "GCDP" | "LDPM" | "DCI" | "FEMDEM",  quantity = LaTeX label,  unit = "" or "mm",
           min, max (numbers),  open_max = true if everything above max has the darkest colour ("> max").
A method without a range (not yet reported) is drawn as an empty row marked "range not reported"."""
import argparse
import os
import tomllib

import numpy as np
import matplotlib.pyplot as plt

import rr_style as S


def fmt(v):
    return f"${v:g}$"


def colorbar(rows, out, width=S.TEXT_WIDTH_IN):
    usetex = S.apply_paper_style()
    by = {r["method"]: r for r in rows}
    n = len(S.COLORBAR_ORDER)
    fig = plt.figure(figsize=(width, 0.2 * n + 0.08))
    grad = np.linspace(0, 1, 256)[None, :]
    x0, x1 = 0.42, 0.90                        # columns: method | quantity [unit] | min | bar | max
    h = 1.0 / n
    for k, m in enumerate(S.COLORBAR_ORDER):
        y = 1.0 - (k + 1) * h
        ax = fig.add_axes([x0, y + 0.22 * h, x1 - x0, 0.56 * h])
        ax.set_axis_off()
        r = by.get(m)
        name = S.COLORBAR_LABEL[m]
        fig.text(0.005, y + 0.5 * h, name, ha="left", va="center", color=S.METHODS[m]["color"], weight="bold")
        if r is None or r.get("min") is None:
            ax.add_patch(plt.Rectangle((0, 0), 1, 1, transform=ax.transAxes, fc="none", ec="0.6", lw=0.6, ls="--"))
            ax.text(0.5, 0.5, "range not reported", transform=ax.transAxes, ha="center", va="center", color="0.45")
            continue
        q, u = r["quantity"], r.get("unit", "")
        fig.text(0.33, y + 0.5 * h, q + ("" if not u else f" [{u}]"), ha="right", va="center")
        ax.imshow(grad, aspect="auto", cmap=S.DAMAGE_CMAP, extent=(0, 1, 0, 1))
        ax.add_patch(plt.Rectangle((0, 0), 1, 1, transform=ax.transAxes, fc="none", ec="0.3", lw=0.5))
        fig.text(x0 - 0.008, y + 0.5 * h, fmt(r["min"]), ha="right", va="center")
        fig.text(x1 + 0.008, y + 0.5 * h, ("$\\geq$\\," if r.get("open_max") else "") + fmt(r["max"]), ha="left", va="center")
    fig.savefig(out, bbox_inches="tight", pad_inches=0.01)
    plt.close(fig)
    print("wrote", out)


def colorbar_vertical(r, out, height_in, width_in=0.46):
    """Slim vertical bar to the right of one panel: max (>= if open) above, min below, symbol and unit beside it.
    Drawn at the panel's final height, so the text is at the paper's size."""
    S.apply_paper_style()
    fig = plt.figure(figsize=(width_in, height_in))
    pad = 0.15 / height_in                          # 0.15 in above and below the strip for the end labels
    sw = 0.085 / width_in                           # strip 0.085 in wide
    ax = fig.add_axes([0.02, pad, sw, 1 - 2 * pad])
    ax.set_axis_off()
    xl = 0.02 + sw + 0.06
    if r is None or r.get("min") is None:
        ax.add_patch(plt.Rectangle((0, 0), 1, 1, transform=ax.transAxes, fc="none", ec="0.6", lw=0.6, ls="--"))
        fig.text(xl, 0.5, "range not reported", rotation=90, ha="left", va="center", color="0.45", fontsize=7)
    else:
        ax.imshow(np.linspace(0, 1, 256)[:, None], origin="lower", aspect="auto", cmap=S.DAMAGE_CMAP,
                  extent=(0, 1, 0, 1))
        ax.add_patch(plt.Rectangle((0, 0), 1, 1, transform=ax.transAxes, fc="none", ec="0.3", lw=0.5))
        fig.text(0.0, 1 - pad + 0.02 / height_in, ("$\\geq$" if r.get("open_max") else "") + fmt(r["max"]),
                 ha="left", va="bottom")
        fig.text(0.0, pad - 0.02 / height_in, fmt(r["min"]), ha="left", va="top")
        u = r.get("unit", "")
        fig.text(xl, 0.5, r.get("symbol", r["quantity"]) + (f"\n[{u}]" if u else ""), ha="left", va="center",
                 linespacing=1.3)
    fig.savefig(out)
    plt.close(fig)
    print("wrote", out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config")
    ap.add_argument("--outdir", default="out")
    ap.add_argument("--per-panel", action="store_true",
                    help="a slim vertical bar per method next to its panel instead of the common four-row bar")
    a = ap.parse_args()
    with open(a.config, "rb") as f:
        cfg = tomllib.load(f)
    os.makedirs(a.outdir, exist_ok=True)
    for name, fig in cfg["figure"].items():
        if not a.per_panel:
            colorbar(fig["row"], os.path.join(a.outdir, f"colorbar_{name}.pdf"))
            continue
        by = {r["method"]: r for r in fig["row"]}
        for m in S.COLORBAR_ORDER:
            colorbar_vertical(by.get(m), os.path.join(a.outdir, f"colorbar_{name}_{m}.pdf"), fig.get("height_in", 2.0))


if __name__ == "__main__":
    main()
