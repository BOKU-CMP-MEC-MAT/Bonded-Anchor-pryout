# Round-robin plotting & video kit — bonded anchors (edge breakout, pryout)

One kit for all groups, so that every damage/crack figure, every video and every force–displacement plot in the
paper has the **same camera, frame, colours, threshold, fonts and size**, whatever code produced the results.

Everything visual is fixed in `rr_style.py` (do not edit it; ask the coordinator if something must change).
Everything that differs between codes (file format, field names, units, axes, symmetry) goes into **your TOML config**.

| file | what it does |
|---|---|
| `check_model.py`  | **run first**: lists your blocks/fields, maps your model into the paper frame, runs checks, writes `*_CHECK.png` |
| `render_figure.py` | paper figure of the damage/crack pattern (PNG, fixed camera and crop) |
| `make_video.py` | standard video: damage evolution + synchronised F–u curve + orbit (MP4, 1920×1080, 30 fps) |
| `plot_force_displacement.py` | F–u plot in the paper style (PDF/PNG) + the standard CSV for the comparison figures |
| `rr_style.py`, `rr_core.py` | shared standard and machinery (do not edit) |
| `configs/TEMPLATE_*.toml` | templates for LDPM, DCI and FEM-DEM |
| `configs/EXAMPLE_filled_LDPM_edge_c1_100.toml` | a filled-in config (fictitious LDPM output) |
| `examples/` | reference output of the GCDP model (figures, check picture, video) and a video frame of a discrete model, to compare your output against |

## 1. Install

Python ≥ 3.9 with
```
pip install "pyvista>=0.43" vtk numpy pandas matplotlib pillow "imageio[ffmpeg]" tomli
```
(`tomli` is only needed for Python < 3.11.) LaTeX is optional; the F–u plot uses it if `latex` is installed.
Without a display (cluster, ssh): prefix the commands with `xvfb-run -a` (package `xvfb`), or use a VTK wheel with
EGL/OSMesa off-screen rendering.

## 2. Coordinate frame of the paper (all benchmarks), lengths in mm

| | |
|---|---|
| origin | anchor axis on the concrete surface |
| x | direction of the shear load (towards the free edge for edge breakout) |
| y | vertical; concrete at y ≤ 0, plate / fixture at y ≥ 0 |
| z | horizontal, perpendicular to the load; symmetry plane z = 0 |
| free edge | x = c1 (edge breakout) |

Your model does not have to be in this frame: the `[transform]` section of the config maps it
(`scale` → mm, `axes` permutation/sign, `translate`, `mirror_z` for half models). `check_model.py` tells you whether
the mapping is right; **all checks must say `ok`** before you render anything.

Benchmark cases (`benchmark` / `case` in the config):

| benchmark | case | reference block (paper frame, mm) | end of loading | experiment F_max |
|---|---|---|---|---|
| `edge` | `c1_50`  | x [−350, 50],  y [−300, 0], z ±320 | u = 5 mm | 16.09 ± 1.77 kN |
| `edge` | `c1_100` | x [−350, 100], y [−300, 0], z ±470 | u = 5 mm | 33.22 ± 0.49 kN |
| `edge` | `c1_150` | x [−350, 150], y [−300, 0], z ±620 | u = 5 mm | 64.99 ± 1.56 kN |
| `pryout` | `hef70` | x ±250, y [−240, 0], z ±250 | u = 5 mm | 84.7 ± 9.5 kN |

## 3. Workflow (one config per benchmark case)

### Writing your config

Each group writes one small TOML file per benchmark case (edge c1 = 50, 100, 150 and pryout hef = 70, i.e. four files).
Copy the template of your method from `configs/` and replace everything in `<...>`;
`configs/EXAMPLE_filled_LDPM_edge_c1_100.toml` shows a complete one.

| section | what you fill in |
|---|---|
| top | `group`, `method` (`LDPM`, `DCI`, `FEMDEM`; sets the colour), `benchmark` (`edge`, `pryout`), `case` (`c1_50`, `c1_100`, `c1_150`, `hef70`) |
| `[results]` | `path` to your 3D output (`.vtu`/`.vtk` per step with `*`, `.pvd`, `.vtm` or EnSight `.case`); with `*`, also `times` (one per file) |
| `[transform]` | how your coordinates map onto the paper frame of section 2: `scale` (1000 for m), `axes`, `translate`, `mirror_z = true` for a half model |
| `[[damage]]` | the field that shows the cracks (`field`), how it is stored (`mode`, section 4) and your crack criterion (`threshold`, `clim`, `label`) |
| `[steel]` | names of your steel parts if you export them; otherwise the anchor of the specification is drawn |
| `[force]` | your force–displacement CSV: column names, `u_factor` (→ mm) and `F_factor` (→ kN, sign, × 2 for a half model) |

Relative paths are relative to the config file. `check_model.py` tells you whether the config is right.


```
cp configs/TEMPLATE_LDPM_edge_c1_100.toml configs/my_edge_c1_100.toml     # fill in the <...>
xvfb-run -a python check_model.py            configs/my_edge_c1_100.toml  # 1. all checks ok? look at out/*_CHECK.png
xvfb-run -a python render_figure.py          configs/my_edge_c1_100.toml  # 2. paper figure (iso view)
xvfb-run -a python render_figure.py          configs/my_edge_c1_100.toml --all-views   # optional: top / front / edge
xvfb-run -a python make_video.py             configs/my_edge_c1_100.toml --preview 0.5 # 3a. check one frame
xvfb-run -a python make_video.py             configs/my_edge_c1_100.toml               # 3b. the video
python plot_force_displacement.py configs/my_edge_c1_50.toml configs/my_edge_c1_100.toml configs/my_edge_c1_150.toml
```
Everything is written to `out/` with the standard names `<method>_<group>_<benchmark>_<case>[_view].png|.mp4`
and `..._Fu.csv`.

Views: `iso` (the paper view), `top`, `front` (section on the symmetry plane z = 0; the scene is cut there),
`edge` (edge breakout only, looking at the free edge face).

## 4. How your damage / cracks are shown

The paper shows the **solid zone d ≥ 0.9**, coloured from light (0.9) to dark red (1), inside the translucent block,
steel in grey. Choose the `mode` of each `[[damage]]` layer to match how your code stores failure:

| mode | for | what is drawn |
|---|---|---|
| `volume` | continuum damage on cells or nodes (GCDP, FEM part of FEM-DEM) | region with field ≥ threshold (cell data are averaged to the nodes first) |
| `cells` | facets / interface / crack elements (LDPM facets, DCI interface elements, FEM-DEM crack faces) | the elements with field ≥ threshold |
| `points` | particles / nodes (DEM particles, LDPM particle centres) | spheres (`radius` in mm or `radius_field`) at points with field ≥ threshold |

Several layers can be combined (e.g. FEM-DEM: continuum `volume` + detached particles `points`). For a scalar
damage the paper uses `threshold = 0.9`, `clim = [0.9, 1.0]`. **Each group chooses the criterion that marks a macro
crack in its own model** (e.g. a crack opening for LDPM facets, the interface damage for the cohesive interfaces, the
damage or fracture state for FEM-DEM): set `field`, `threshold` and `clim` accordingly, describe it in `label` (shown on
the colour bar of the video), and state it when you send your results (section 6).
If steel and concrete are in one grid, select by material with `region_field` / `region_values`.
Steel parts: list their blocks in `[steel] blocks`; if you do not export them, the idealised anchor (and plate, washer,
nut for pryout) of the specification is drawn instead.

## 5. Force–displacement and synchronisation of the video

`[force]` reads a CSV (header or column indices, any delimiter). The load must be the **total** shear load in kN
(`F_factor` handles N→kN, sign and ×2 for a half model); displacement in mm (`u_factor`). The video needs to know which
displacement belongs to each result step; give **one** of
* `time_col` in the force file, with the same time as your result files (`.pvd`/`.case` time values, or
  `results.times` for a glob of files) — preferred;
* `u_per_time` (u = factor · time);
* `results.step_u = [...]`, the displacement of each result step.

The video timing is fixed: 2.5 s intro card, 12 s evolution (the marker runs along your F–u curve at constant
speed in time and the 3D panel shows the nearest result step), 1.5 s hold, 8 s orbit of the final pattern.
For a smooth video export ≥ 50 result steps; `--max-steps N` makes a quick draft.

## 6. What to send to the coordinator (per case)

1. `out/<stem>_iso.png` (paper figure; do not rescale or annotate it),
2. `out/<stem>.mp4`,
3. `out/<stem>_Fu.csv` (+ the PDF of the F–u plot),
4. your TOML config (so that the figure can be regenerated).
5. one sentence on the crack / damage criterion you used (field and threshold) for the figure caption.

## 7. Troubleshooting

* *no block matches*: the error lists the block names in your file; use one of them (glob patterns allowed).
* *black / empty picture on a cluster*: run with `xvfb-run -a`, or `export PYVISTA_OFF_SCREEN=true` with an EGL VTK.
* *EnSight with several time sets*: the set with the most steps is used; force another with `results.time_set`.
* *picture shows only part of the cone*: the frame is fixed on purpose; check the `[transform]` with `check_model.py`.
* *video jumps*: too few result steps exported, or the time of the force file does not match the result time.
