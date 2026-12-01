#!/usr/bin/env python3
"""Step 1 for every group: check that the config reads your results and maps them into the paper frame.

    python check_model.py my_config.toml            # (xvfb-run -a on a headless machine)

Prints the blocks / fields of your file, the bounds after the [transform], the damage range per layer and a list of
checks; writes out/<stem>_CHECK.png with your model (light blue) over the reference block (black wireframe), the
anchor axis (red), the load direction (red arrow) and, for edge breakout, the free edge x = c1 (blue plane)."""
import argparse
import os

import numpy as np
import pyvista as pv

import rr_core as C
import rr_style as S


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config")
    ap.add_argument("--step", type=int, default=-1)
    ap.add_argument("--outdir", default="out")
    a = ap.parse_args()
    cfg = C.load_config(a.config)
    spec = C.case_spec(cfg)
    res = C.select_results(cfg)
    series = C.Series(res)
    print(f"results: {res['path']}\n  {len(series)} step(s), times {series.times[0]:g} ... {series.times[-1]:g}")
    data = series.read(a.step)

    print("\nblocks (name: cells, points | point fields | cell fields):")
    for name, m in C.walk_blocks(data):
        print(f"  {name}: {m.n_cells}, {m.n_points} | {list(m.point_data)} | {list(m.cell_data)}")

    ok = True
    print("\nlayers in the paper frame (mm):")
    models = []
    for k, layer in enumerate(cfg["damage"]):
        m = C.to_paper_frame(C._region(C.pick_blocks(data, layer.get("block", "")), layer), cfg)
        models.append(m)
        v = C._field_values(m, layer["field"], layer.get("component"))
        b = np.round(m.bounds, 1)
        print(f"  damage[{k}] block={layer.get('block', '')!r} field={layer['field']!r} mode={layer.get('mode', 'volume')}"
              f"\n     bounds x[{b[0]}, {b[1]}] y[{b[2]}, {b[3]}] z[{b[4]}, {b[5]}]"
              f"\n     {layer['field']}: min {np.nanmin(v):.3g}, max {np.nanmax(v):.3g},"
              f" entities >= threshold: {(v >= layer.get('threshold', S.DAMAGE_THRESHOLD)).sum()}")
    steel = C.steel_geometry(data, cfg)

    B = spec["box"]
    allb = np.array([m.bounds for m in models])
    lo, hi = allb[:, 0::2].min(0), allb[:, 1::2].max(0)
    tol = 2.0
    print("\nchecks:")

    def check(cond, msg):
        nonlocal ok
        print(("  ok    " if cond else "  FAIL  ") + msg)
        ok &= bool(cond)

    specimen = spec.get("kind") == "specimen"
    if specimen:                                    # calibration test: the model must fill the specimen
        tol_s = 0.02 * max(B[1] - B[0], B[3] - B[2])
        for ax_i, name in enumerate("xyz"):
            good = abs(lo[ax_i] - B[2 * ax_i]) < tol_s and abs(hi[ax_i] - B[2 * ax_i + 1]) < tol_s
            check(good, f"{name} in [{lo[ax_i]:.1f}, {hi[ax_i]:.1f}] = specimen [{B[2 * ax_i]:.0f}, {B[2 * ax_i + 1]:.0f}]"
                  + (" -- quarter/half model? transform.mirror = [\"x\", \"z\"]; m? scale = 1000"
                     if not good else ""))
    else:
        check(hi[1] <= tol, f"concrete lies at y <= 0 (max y = {hi[1]:.1f})")
        check(lo[0] < -tol < tol < hi[0] and lo[2] < -tol, "anchor axis x = z = 0 lies inside the concrete")
    if not specimen and cfg["transform"].get("mirror_z"):
        check(abs(hi[2] + lo[2]) < tol, f"mirrored model symmetric about z = 0 (z in [{lo[2]:.1f}, {hi[2]:.1f}])")
    elif not specimen:
        check(abs(hi[2] + lo[2]) < tol, f"full model symmetric about z = 0 (z in [{lo[2]:.1f}, {hi[2]:.1f}])"
              " -- half model? set transform.mirror_z = true")
    if spec["free_edge_x"] is not None:
        check(abs(hi[0] - spec["free_edge_x"]) < tol, f"free edge at x = c1 = {spec['free_edge_x']:.0f} (max x = {hi[0]:.1f})")
    if not specimen:
        check(lo[1] >= B[2] - 400, f"depth plausible in mm (min y = {lo[1]:.1f}; m -> mm needs transform.scale = 1000)")

    force = C.read_force(cfg)
    if force is not None:
        cv = S.CURVES[C.curve_kind(spec)]
        unit = cv["yunit"]
        em, es = C.exp_peak(spec)
        i = int(np.argmax(force["y"]))
        print(f"\ncurve ({cv['csv']}): peak {force['y'][i]:.2f} {unit} at x = {force['x'][i]:.4g}, "
              f"x_end = {force['x'][-1]:.4g} (experiment {em:.2f} +- {es:.2f} {unit})")
        check(force["y"][i] > 0, "force positive (use F_factor = -1 ... or abs = true if your reaction is negative)")
        hint = {"force_displacement": "peak force in kN and total (x 2 for a half model: F_factor)",
                "f_cmod": "peak load in kN and total (x 4 for a quarter model: F_factor = 4e-3 from N)",
                "stress_strain": "peak stress in MPa (F in kN and total, or input = \"stress_strain\")"}[C.curve_kind(spec)]
        check(0.2 * em < force["y"][i] < 5 * em, hint)
        if specimen:
            check(0 < force["x"][-1] < 20 * spec["xlim"][1],
                  f"x in the units of the plot ({cv['xlabel_mathtext'] if 'xlabel_mathtext' in cv else cv['xlabel']}): "
                  "u_factor / u_col")
        us = C.step_displacements(cfg, series, force)
        print(f"  result steps -> x: {us[0]:.4g} ... {us[-1]:.4g}")

    # picture
    os.makedirs(a.outdir, exist_ok=True)
    pl = pv.Plotter(off_screen=True, window_size=(1400, 1100))
    pl.set_background("white")
    for m in models:
        pl.add_mesh(m.extract_surface(), color="#9cc3e6", opacity=0.35)
    if steel is not None:
        pl.add_mesh(steel, color="#59616d")
    pl.add_mesh(pv.Box(bounds=B).outline(), color="black", line_width=2)
    if specimen:                                     # load on top, downwards
        L = 0.35 * (B[3] - B[2])
        pl.add_mesh(pv.Arrow(start=(0, B[3] + 20 + L, 0), direction=(0, -1, 0), scale=L), color="red")
    else:
        pl.add_mesh(pv.Line((0, B[2], 0), (0, 60, 0)), color="red", line_width=5)
        L = 0.35 * (B[1] - B[0])
        pl.add_mesh(pv.Arrow(start=(0, 70, 0), direction=(1, 0, 0), scale=L), color="red")
    if spec["free_edge_x"] is not None:
        c1 = spec["free_edge_x"]
        pl.add_mesh(pv.Plane(center=(c1, -150, 0), direction=(1, 0, 0), i_size=2 * B[5], j_size=300), color="blue",
                    opacity=0.25)
    pl.add_axes(line_width=4)
    sc = 0.62 * max(B[1] - B[0], B[5] - B[4]) if not specimen else 0.75 * max(B[1] - B[0], B[3] - B[2], B[5] - B[4])
    C.apply_camera(pl, C.fit_camera(cfg, "iso", (1400, 1100)) | {"scale": sc})
    out = os.path.join(a.outdir, f"{C.out_stem(cfg)}_CHECK.png")
    pl.screenshot(out)
    print(f"\nwrote {out}\n" + ("ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED -- fix [transform] / [force] first"))


if __name__ == "__main__":
    main()
