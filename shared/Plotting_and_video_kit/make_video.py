#!/usr/bin/env python3
"""Standard round-robin video: damage evolution next to the force-displacement curve, then an orbit of the final state.

    python make_video.py my_config.toml                    # -> out/<method>_<group>_<bm>_<case>.mp4
    python make_video.py my_config.toml --preview 0.5      # one PNG frame at 50 % of the evolution (check layout first)
    python make_video.py my_config.toml --no-orbit --view front

On a machine without display:  xvfb-run -a python make_video.py ...
Layout and timing are fixed in rr_style.VIDEO (1920x1080, 30 fps, H.264):
    intro card -> evolution (camera fixed, marker runs along F-u) -> hold -> orbit of the final damage pattern.
The 3D panel uses the same camera, colours and threshold as the paper figure (render_figure.py)."""
import argparse
import os
import time

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.cm import ScalarMappable
from matplotlib.colors import Normalize

import rr_core as C
import rr_style as S

V = S.VIDEO


# =====================================================================================================================
# Frame layout (matplotlib draws all text -> identical fonts for every group)
# =====================================================================================================================
class Layout:
    def __init__(self, cfg, spec, force, clim, label):
        plt.rcParams.update(S.video_rc())
        W, H = V["size"]
        rw, rh = V["render"]
        self.fig = fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor="white")
        col = C.method_color(cfg)
        top = rh / H
        # banner
        bax = fig.add_axes([0, top, 1, 1 - top])
        bax.set_axis_off()
        bax.add_patch(plt.Rectangle((0, 0), 1, 1, transform=bax.transAxes, color="#f2f3f5"))
        bax.add_patch(plt.Rectangle((0, 0), 0.006, 1, transform=bax.transAxes, color=col))
        bax.text(0.02, 0.5, spec["title"], va="center", ha="left", fontsize=24, transform=bax.transAxes)
        mname = S.METHODS.get(cfg["method"], {}).get("name", cfg["method"])
        bax.text(0.98, 0.62, mname, va="center", ha="right", fontsize=19, color=col, transform=bax.transAxes)
        bax.text(0.98, 0.25, cfg["group"], va="center", ha="right", fontsize=15, color="0.35", transform=bax.transAxes)
        # 3D panel
        self.ax3d = fig.add_axes([0, 0, rw / W, top])
        self.ax3d.set_axis_off()
        self.im = self.ax3d.imshow(np.full((rh, rw, 3), 255, np.uint8), interpolation="none", aspect="auto")
        # F-u chart
        x0 = rw / W + 0.065
        ax = self.ax = fig.add_axes([x0, 0.31, 0.97 - x0, 0.45])
        self.cv = cv = S.CURVES[C.curve_kind(spec)]
        specimen = spec.get("kind") == "specimen"
        C.draw_experiment(ax, spec, "curves", lw_scale=1.4, label_tests="experiments")
        C.draw_experiment(ax, spec, "lines")
        if not specimen:
            exp = spec["exp"]
            ax.lines[-1].set_label(rf"experiment, mean $\pm$ std ({exp['mean']:.1f} kN)")
        self.has_force = force is not None
        if self.has_force:
            ghost = dict(color=col, alpha=0.3) if specimen else dict(color="0.75")   # grey = experiments there
            ax.plot(force["x"], force["y"], lw=1.6, zorder=2, **ghost)
            self.line, = ax.plot([], [], color=col, lw=2.8, zorder=3, label=cfg["method"])
            self.dot, = ax.plot([], [], "o", ms=11, color=col, mec="white", mew=1.5, zorder=4)
        else:
            self.line = self.dot = None
        if specimen:                                         # fixed axes of the paper figure
            ax.set_xlim(*spec["xlim"]); ax.set_ylim(*spec["ylim"])
        else:
            pk = exp["mean"] + exp["std"]
            umax = max(spec["u_end"], float(np.nanmax(force["x"]))) if self.has_force else spec["u_end"]
            fmax = max(float(np.nanmax(force["y"])), pk) if self.has_force else pk
            ax.set_xlim(0, 1.02 * umax)
            ax.set_ylim(0, 1.15 * fmax)
        ax.set_xlabel(cv["video_xlabel"])
        ax.set_ylabel(cv["video_ylabel"])
        ax.legend(loc="lower left", bbox_to_anchor=(-0.02, 1.01), frameon=False, ncol=1)
        self.info = fig.text(x0, 0.195, "", fontsize=18, ha="left", va="center")
        # damage colour bar
        cax = fig.add_axes([x0 + 0.02, 0.115, 0.97 - x0 - 0.04, 0.022])
        cb = fig.colorbar(ScalarMappable(Normalize(*clim), S.DAMAGE_CMAP), cax=cax, orientation="horizontal")
        cb.set_label(label, fontsize=16)
        cb.ax.tick_params(labelsize=14)
        fig.text(x0, 0.018, "translucent: concrete " + ("specimen,  grey: platens / rollers" if specimen else
                                                          "block,  grey: steel"), fontsize=13, color="0.4")
        self.intro = None

    def set_intro(self, cfg, spec, alpha):
        if self.intro is None:
            mname = S.METHODS.get(cfg["method"], {}).get("name", cfg["method"])
            self.intro = [
                self.fig.text(0.5, 0.60, spec["title"], ha="center", fontsize=40),
                self.fig.text(0.5, 0.49, mname, ha="center", fontsize=28, color=C.method_color(cfg)),
                self.fig.text(0.5, 0.42, cfg["group"], ha="center", fontsize=22, color="0.35"),
                self.fig.text(0.5, 0.30, cfg.get("video_note", "Round-robin benchmark of bonded anchors"),
                              ha="center", fontsize=17, color="0.45"),
            ]
            self.veil = self.fig.add_artist(plt.Rectangle((0, 0), 1, 1, transform=self.fig.transFigure,
                                                          color="white", zorder=50))
            for t in self.intro:
                t.set_zorder(51)
        self.veil.set_alpha(alpha)
        for t in self.intro:
            t.set_alpha(alpha)
            t.set_visible(alpha > 0)
        self.veil.set_visible(alpha > 0)

    def frame(self, img, u=None, F=None, upto=None, force=None):
        self.im.set_data(img)
        if self.has_force and u is not None:
            m = force["x"] <= u + 1e-12 if upto is None else np.arange(len(force["x"])) <= upto
            self.line.set_data(force["x"][m], force["y"][m])
            self.dot.set_data([u], [F])
            self.info.set_text(self.cv["info"].format(x=u, y=F))
        self.fig.canvas.draw()
        return np.asarray(self.fig.canvas.buffer_rgba())[..., :3].copy()


# =====================================================================================================================
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config")
    ap.add_argument("--view", default="iso")
    ap.add_argument("--outdir", default="out")
    ap.add_argument("--preview", type=float, default=None, help="write one frame at this fraction of the evolution")
    ap.add_argument("--no-intro", action="store_true")
    ap.add_argument("--no-orbit", action="store_true")
    ap.add_argument("--max-steps", type=int, default=None, help="render at most this many result steps (draft)")
    a = ap.parse_args()

    cfg = C.load_config(a.config)
    spec = C.case_spec(cfg)
    series = C.Series(C.select_results(cfg, need_series=True))
    if len(series) < 2:
        raise SystemExit("the video needs a time series with several result steps (results.path)")
    force = C.read_force(cfg)
    us = C.step_displacements(cfg, series, force)
    layer0 = cfg["damage"][0]
    thr = float(layer0.get("threshold", S.DAMAGE_THRESHOLD))
    clim = tuple(layer0.get("clim", (thr, S.DAMAGE_CLIM[1])))
    label = layer0.get("label", r"damage $d$ [-]  (solid zone: $d \geq %.2g$)" % thr)
    os.makedirs(a.outdir, exist_ok=True)
    stem = C.out_stem(cfg) + ("" if a.view == "iso" else f"_{a.view}")

    # frame schedule: parameter = load-point displacement (or time if the force file has a time column)
    fps = V["fps"]
    n_evo = int(round(V["evolution_s"] * fps))
    t_steps = series.times
    use_time = force is not None and force["t"] is not None
    if use_time:
        s_steps = t_steps
        s_frames = np.linspace(t_steps[0], t_steps[-1], n_evo)
        u_frames = np.interp(s_frames, force["t"], force["x"])
        F_frames = np.interp(s_frames, force["t"], force["y"])
        upto = [int(np.searchsorted(force["t"], s, side="right")) - 1 for s in s_frames]
    else:
        s_steps = us
        u_frames = np.linspace(us[0], us[-1], n_evo)
        s_frames = u_frames
        F_frames = np.interp(u_frames, force["x"], force["y"]) if force is not None else np.zeros(n_evo)
        upto = [None] * n_evo
    candidates = np.arange(len(series))
    if a.max_steps and len(series) > a.max_steps:
        candidates = np.unique(np.linspace(0, len(series) - 1, a.max_steps).round().astype(int))
    step_of_frame = [int(candidates[np.argmin(np.abs(s_steps[candidates] - s))]) for s in s_frames]

    scene = C.Scene(cfg, V["render"], a.view)
    lay = Layout(cfg, spec, force, clim, label)
    cache = {}

    def render_step(k):
        if k not in cache:
            print(f"  step {k}/{len(series) - 1}  t = {t_steps[k]:.4g}  x = {us[k]:.4g}", flush=True)
            scene.update(series.read(k), log=False)
            cache.clear()                          # only the current step is needed (frames are monotonic)
            cache[k] = scene.screenshot()
        return cache[k]

    if a.preview is not None:
        i = int(np.clip(a.preview, 0, 1) * (n_evo - 1))
        img = lay.frame(render_step(step_of_frame[i]), u_frames[i], F_frames[i], upto[i], force)
        out = os.path.join(a.outdir, f"{stem}_preview.png")
        plt.imsave(out, img)
        print("wrote", out)
        return

    import imageio.v2 as imageio
    out = os.path.join(a.outdir, f"{stem}.mp4")
    writer = imageio.get_writer(out, fps=fps, codec="libx264", macro_block_size=8, quality=None,
                                ffmpeg_params=["-crf", str(V["crf"]), "-pix_fmt", "yuv420p", "-preset", "medium"])
    t0 = time.time()
    # 1) intro card over the first frame
    if not a.no_intro:
        first = render_step(step_of_frame[0])
        n_in = int(V["intro_s"] * fps)
        n_fade = int(0.6 * fps)
        for j in range(n_in):
            alpha = 1.0 if j < n_in - n_fade else (n_in - j) / n_fade
            lay.set_intro(cfg, spec, alpha)
            writer.append_data(lay.frame(first, u_frames[0], F_frames[0], upto[0], force))
        lay.set_intro(cfg, spec, 0.0)
    # 2) evolution
    print(f"evolution: {n_evo} frames, {len(set(step_of_frame))} result steps")
    for i in range(n_evo):
        writer.append_data(lay.frame(render_step(step_of_frame[i]), u_frames[i], F_frames[i], upto[i], force))
    # 3) hold + 4) orbit of the final state
    last = lay.frame(render_step(step_of_frame[-1]), u_frames[-1], F_frames[-1], upto[-1], force)
    for _ in range(int(V["hold_s"] * fps)):
        writer.append_data(last)
    if not a.no_orbit:
        n_orb = int(V["orbit_s"] * fps)
        print(f"orbit: {n_orb} frames")
        for j in range(1, n_orb + 1):
            az = V["orbit_deg"] * (0.5 - 0.5 * np.cos(np.pi * j / n_orb))        # ease in / out
            writer.append_data(lay.frame(scene.screenshot(azimuth=az), u_frames[-1], F_frames[-1], upto[-1], force))
        for _ in range(int(V["hold_s"] * fps)):
            writer.append_data(last)
    writer.close()
    scene.pl.close()
    print(f"wrote {out}  ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
