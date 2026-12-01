# Round-robin plotting & video kit — bonded anchors (edge breakout, pryout) and concrete calibration tests

One kit for all groups, so that every damage/crack figure, every video and every force–displacement plot in the
paper has the **same camera, frame, colours, threshold, fonts and size**, whatever code produced the results.

Everything visual is fixed in `rr_style.py` (do not edit it; ask the coordinator if something must change).
Everything that differs between codes (file format, field names, units, axes, symmetry) goes into **your TOML config**.

| file | what it does |
|---|---|
| `check_model.py`  | **run first**: lists your blocks/fields, maps your model into the paper frame, runs checks, writes `*_CHECK.png` |
| `render_figure.py` | paper figure of the damage/crack pattern (PNG, fixed camera and crop) |
| `make_video.py` | standard video: damage evolution + synchronised F–u curve + orbit (MP4, 1920×1080, 30 fps) |
| `plot_force_displacement.py` | F–u plot in the paper style (PDF/PNG) + the standard CSV for the comparison figures (calibration tests: σ–ε and F–CMOD) |
| `compare_calibration.py` | coordinator: the calibration figure of the paper (sketches + cube / cylinder / notched beam curves of all groups) |
| `gid2vtk.py` | converts GiD ASCII post files (`.msh` + `.res`) to a ParaView `.pvd` the kit reads (see *Input formats*) |
| `rr_style.py`, `rr_core.py`, `rr_sketches.py` | shared standard and machinery (do not edit) |
| `configs/TEMPLATE_*.toml` | templates for LDPM, DCI and FEM-DEM; `TEMPLATE_calibration_{cube,cylinder,tpb}.toml` for any method |
| `configs/paper/` | the GCDP runs of the paper: reproduce its numbers and figures (section 8) |
| `configs/EXAMPLE_filled_LDPM_edge_c1_100.toml` | a filled-in config (fictitious LDPM output) |
| `examples/` | reference output of the GCDP model (figures, check picture, video) and a video frame of a discrete model, to compare your output against |

## 1. Install

Python ≥ 3.9 with
```
pip install "pyvista>=0.43" vtk numpy pandas matplotlib pillow "imageio[ffmpeg]" tomli openpyxl
```
(`tomli` is only needed for Python < 3.11; `openpyxl` reads the measured TPB curves.) Tested with Python 3.12, PyVista 0.46 and VTK 9.5 on Linux.
LaTeX is optional; the F–u plot uses it if `latex` is installed.

* **Desktop (Linux, Windows, macOS):** run the scripts with `python …`; no window opens, the pictures are rendered
  off screen.
* **Cluster or ssh without a display:** prefix the commands with `xvfb-run -a` (package `xvfb`), or use a VTK wheel
  with EGL/OSMesa off-screen rendering.

Run the scripts from the kit folder (`out/` is created in the current folder).

**Input formats.** The kit reads every format PyVista reads: `.vtu`/`.vtk` (one file per output step), `.pvd`,
`.vtm`, EnSight `.case`, and more. Codes that write only their own format must convert first, e.g. Abaqus `.odb` or
GiD `.post.res` → VTK (with ParaView, or the export of your code). For GiD ASCII output (`.msh` + `.res`) use
`python gid2vtk.py case.msh case.res out_dir`: it writes `out_dir/case.pvd` (one block per GiD mesh, Gauss-point
results as cell data, nodal results as point data, all time steps), which you give as `[results] path`. DEM
spheres become one point per particle with the point fields `Radius` and `particle` (= 1), so a `points` layer
takes `field = "particle"`, `threshold = 0.5`, `radius_field = "Radius"`. Export the concrete with the damage/crack field and,
if possible, the steel parts.

**Run time.** A figure takes seconds; a video takes about 5–8 minutes for 400–600 result steps (CPU).

## 2. Coordinate frame of the paper (all benchmarks), lengths in mm

| | |
|---|---|
| origin | anchor axis on the concrete surface |
| x | direction of the shear load (towards the free edge for edge breakout) |
| y | vertical; concrete at y ≤ 0, plate / fixture at y ≥ 0 |
| z | horizontal, perpendicular to the load; symmetry plane z = 0 |
| free edge | x = c1 (edge breakout) |

Your model does not have to be in this frame: the `[transform]` section of the config maps it
(`scale` → mm, `axes` permutation/sign, `translate`, `mirror_z = true` or `mirror = ["z"]` for half models,
`mirror = ["x", "z"]` for quarter models). `check_model.py` tells you whether
the mapping is right; **all checks must say `ok`** before you render anything.

Benchmark cases (`benchmark` / `case` in the config):

| benchmark | case | reference block (paper frame, mm) | end of loading | experiment F_max |
|---|---|---|---|---|
| `edge` | `c1_50`  | x [−350, 50],  y [−300, 0], z ±320 | u = 5 mm | 16.09 ± 1.77 kN |
| `edge` | `c1_100` | x [−350, 100], y [−300, 0], z ±470 | u = 5 mm | 33.22 ± 0.49 kN |
| `edge` | `c1_150` | x [−350, 150], y [−300, 0], z ±620 | u = 5 mm | 64.99 ± 1.56 kN |
| `pryout` | `hef70` | x ±250, y [−240, 0], z ±250 | u = 5 mm | 84.7 ± 9.5 kN |
| `calibration` | `cube` | x ±75, y [0, 150], z ±75 | plot to ε = 10 ‰ | 34.33 MPa (mean curve) |
| `calibration` | `cylinder` | axis y, y [0, 300], radius 75 | plot to ε = 10 ‰ | 32.30 MPa (mean curve) |
| `calibration` | `tpb` | x ±200 (notch at x = 0), y [0, 100], z ±50 | plot to CMOD = 1 mm | 4.64 kN (mean of 4 peaks) |

The calibration tests have their own frames (section 6): y is vertical as for the anchors, but the specimen stands on
y = 0.


## 3. Workflow (one config per benchmark case)

### Writing your config

Each group writes one small TOML file per benchmark case (edge c1 = 50, 100, 150 and pryout hef = 70, i.e. four files).
Copy the template of your method from `configs/` and replace everything in `<...>`;
`configs/EXAMPLE_filled_LDPM_edge_c1_100.toml` shows a complete one. There is one template per method: for the other
cases, copy it again and change `benchmark`, `case` and the paths.

| section | what you fill in |
|---|---|
| top | `group`, `method` (`LDPM`, `DCI`, `FEMDEM`; sets the colour), `benchmark` (`edge`, `pryout`), `case` (`c1_50`, `c1_100`, `c1_150`, `hef70`) |
| `[results]` | `path` to your 3D output (`.vtu`/`.vtk` per step with `*`, `.pvd`, `.vtm` or EnSight `.case`); with `*`, also `times` (one per file). A single file (one output step) is enough for the figures; **the video needs the time series** |
| `[transform]` | how your coordinates map onto the paper frame of section 2: `scale` (1000 for m), `axes`, `translate`, `mirror_z = true` for a half model (on either side, z ≤ 0 or z ≥ 0) |
| `[[damage]]` | the field that shows the cracks (`field`), how it is stored (`mode`, section 4) and your crack criterion (`threshold`, `clim`, `label`) |
| `[steel]` | names of your steel parts if you export them; otherwise the anchor of the specification is drawn |
| `[force]` | your force–displacement CSV (section 5) |

Relative paths are relative to the config file. `check_model.py` tells you whether the config is right.

### Running it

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

**Which step is the paper figure.** `render_figure.py` draws the last result step. The paper shows the state at the
**end of loading** (u = 5 mm, table of section 2). If your last output step is beyond that, set
`figure_step = <index>` in `[results]` (0 = first step, −1 = last), or give it once on the command line with
`--step <index>`.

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
the colour bar of the video), and state it with your results, since the paper gives it in the figure captions.
A vector field (e.g. the crack opening vector) is reduced to its magnitude, or to one component with `component = 0/1/2`.
If steel and concrete are in one grid, select by material with `region_field` / `region_values`.
Steel parts: list their blocks in `[steel] blocks`; if you do not export them, the idealised anchor (and plate, washer,
nut for pryout) of the specification is drawn instead.

## 5. Force–displacement and synchronisation of the video

**Which force and which displacement.** All groups plot the same quantities, as in the paper:

| benchmark | F | u |
|---|---|---|
| `edge` | total shear load (× 2 for a half model) | horizontal displacement u_x applied at the loading end of the fixture (the end of the L-beam) |
| `pryout` | total shear load (× 2 for a half model) | horizontal displacement u_x of the plate edge at the height t_p/3 = 6.667 mm, where it is prescribed |

**Reading the CSV.** `[force]` reads one CSV file:

* with a header line: `header = true` (default), columns by name, e.g. `u_col = "u"`;
* without a header: `header = false`, columns by number, starting at 0, e.g. `time_col = 0`, `F_col = 1`;
* `delimiter`: detected automatically if not given; set it if that fails, e.g. `delimiter = ","` or
  `delimiter = '\s+'` for spaces/tabs;
* `F_factor` converts to kN, fixes the sign (the force must be positive) and applies × 2 for a half model, e.g.
  `F_factor = -2e-3` for a negative reaction of a half model in N; `u_factor` converts to mm.

If force and displacement are in **two files** (e.g. a reaction file and a displacement file, both against time),
give the displacement file separately; it is interpolated onto the times of the force file:
```
[force]
file = "RF_loading.csv"          # time, force
header = false
delimiter = '\s+'
time_col = 0
F_col = 1
F_factor = -2e-3
u_file = "U_loading.csv"         # time, displacement
u_time_col = 0
u_col = 1
```

**Synchronising the video.** The video needs the displacement at each result step; give **one** of
* `time_col` in `[force]`, with the same time as your result files (`.pvd`/`.case` time values, or
  `times` in `[results]` for a glob of files) — preferred;
* `u_per_time` in `[force]` (u = factor · time);
* `step_u = [...]` in `[results]`, the displacement of each result step.

The video timing is fixed: 2.5 s intro card, 12 s evolution (the marker runs along your F–u curve at constant
speed in time and the 3D panel shows the nearest result step), 1.5 s hold, 8 s orbit of the final pattern.
For a smooth video export ≥ 50 result steps; `--max-steps N` makes a quick draft.

## 6. Calibration tests (cube, cylinder, notched beam)

The concrete calibration tests (batch E1) are plotted exactly as in the paper: the 3D damage figures
(`calibration_damage_{tpb,cyl}*.png`) in the look of the anchors, and the curves as in `calibration_tests.pdf`.
Configs: `benchmark = "calibration"`, `case = "cube" | "cylinder" | "tpb"`; start from
`configs/TEMPLATE_calibration_<case>.toml`. The workflow of section 3 is unchanged (check → figure → video → curve).

**Frames (mm).** Cube: x, z in [−75, 75], y in [0, 150]. Cylinder: axis along y, y in [0, 300], axis at x = z = 0.
Notched beam: x along the span with x = 0 at mid-span (notch, load), y in [0, 100] with the bottom face at y = 0, z in
[−50, 50]; supports at x = ±150. A quarter beam (symmetry planes x = 0 and z = 0) takes `mirror = ["x", "z"]`.
The kit draws the platens (Ø190 × 12 mm) and the rollers (Ø15 mm) unless you export your own (`[steel] blocks`).

**Curves.** Same quantities for every group, as in the paper:

| case | x | y | from `[force]` |
|---|---|---|---|
| `cube`, `cylinder` | strain ε [‰] = shortening platen to platen / height | stress σ [MPa] = total load / nominal area (150², π·75²) | `u_col` = shortening [mm], `F_col` = total load [kN]; or `input = "stress_strain"` with `u_col` = strain (`u_factor` → ‰) and `F_col` = stress (`F_factor` → MPa) |
| `tpb` | CMOD [mm] | total load F [kN] | `u_col` = CMOD [mm], `F_col` = load [kN] (× 4 for a quarter model, × 2 for a half model) |

`abs = true` in `[force]` takes |u| and |F| (reactions and shortening are often negative), as the paper scripts do.
`plot_force_displacement.py` writes `..._sigma_eps.csv` (`strain_permille,stress_MPa`) or `..._F_CMOD.csv`
(`CMOD_mm,F_kN`); send these to the coordinator.

**Experiments.** Read at run time from `shared/Calibration_concrete_Edgebreakout`, the files the paper uses: the
individual tests (grey; black for the TPB), the mean curve of the compression tests (`MEAN` columns of the wide CSV,
black), and a dotted line at the mean peak. The compression data are strain [–]
and stress [MPa] (the headers of the `.xlsx` say mm / kN, but the numbers are the same as in the CSV). The TPB curves
are the raw `.xlsx` (CMOD in mm, load in N); the `*_wide.csv` of the TPB is normalised and not used. The axes are
fixed (0–10 ‰ × 0–46 MPa, 0–1 mm × 0–6 kN), so every group's plot has the frame of the paper.

**The paper figure.** The coordinator makes `calibration_tests.pdf` from the groups' configs or CSVs:
```
python compare_calibration.py configs/paper/GCDP_calibration_cube_s001.toml \
    configs/paper/GCDP_calibration_cylinder_s002.toml configs/paper/GCDP_calibration_tpb_s010.toml \
    --csv LDPM:cube:LDPM_cube.csv --csv LDPM:cylinder:LDPM_cylinder.csv --csv LDPM:tpb:LDPM_tpb.csv \
    --csv FEMDEM:cube:FEMDEM_cube.csv ...                       # METHOD:CASE:path of a standard CSV
```

## 7. Troubleshooting

* *no block matches*: the error lists the block names in your file; use one of them (glob patterns allowed).
* *black / empty picture on a cluster*: run with `xvfb-run -a`, or `export PYVISTA_OFF_SCREEN=true` with an EGL VTK.
* *EnSight with several time sets*: the set with the most steps is used; force another with `results.time_set`.
* *picture shows only part of the cone*: the frame is fixed on purpose; check the `[transform]` with `check_model.py`.
* *video jumps*: too few result steps exported, or the time of the force file does not match the result time.
* *"the video needs a time series"*: `path` points to a single output step; export all steps (section 3).

## 8. Reproducing the GCDP results of the paper (`configs/paper/`)

Each config points at the run of the round-robin repository (BOKU-CMP-MEC-MAT/Numerical_Round_Robin_Test_2026)
that produced a number of the paper. Forces come from the run's CSVs in the repository, so the peaks are reproduced
from git alone:
```
export RR_REPO=<path of your Numerical_Round_Robin_Test_2026 checkout>
python plot_force_displacement.py configs/paper/GCDP_edge_c1_50_s018.toml configs/paper/GCDP_edge_c1_100_s031.toml \
                                  configs/paper/GCDP_edge_c1_150_s014.toml
python render_figure.py configs/paper/GCDP_calibration_tpb_s010.toml           # = figures/calibration_damage_tpb.png
python compare_calibration.py configs/paper/GCDP_calibration_*.toml --csv ...  # = figures/calibration_tests.pdf
```
"Identical": `calibration_tests.png` pixel for pixel with the LDPM and FEM-DEM CSVs of the paper repository
(`scripts/data/`), apart from the dashed f_cy line of the cylinder panel, which the kit no longer draws; the damage
pictures up to anti-aliasing of single pixels.

| config | repository run | paper | reproduced |
|---|---|---|---|
| `GCDP_edge_c1_50_s018` | `03_edge_breakout/c1_50/setups/s018_csection`, LEO5 8021060 | table: 17.3 kN | 17.30 kN |
| `GCDP_edge_c1_100_s031` | `03_edge_breakout/c1_100/setups/s031_csection`, LEO5 8021059 | table: 44.3 kN, damage figure | 44.28 kN |
| `GCDP_edge_c1_150_s014` | `03_edge_breakout/c1_150/setups/s014_csection`, LEO5 8016658 | table: 74.9 kN | 74.92 kN |
| `GCDP_pryout_hef70_s038_reference` | `04_pryout/hef70/setups/s038_…_u6mm`, LEO5 8014604 | metrics table: 122.1 kN at 4.22 mm | 122.05 kN at 4.224 mm |
| `GCDP_pryout_hef70_s039_rigidblock` | `04_pryout/hef70/setups/s039_…_rigidblock_u6mm`, LEO5 7958753 | metrics table: 130.2 kN; damage figure (b) | 130.19 kN at 4.841 mm |
| `GCDP_pryout_hef70_s027_initrefined` | `04_pryout/hef70/setups/s027_…_bulkvisc`, LEO5 7852877 | damage figure (a): 121.2 kN | 121.22 kN |
| `GCDP_calibration_cube_s001` | uc-cube-s001 (not yet in the repository: `$CUBE_RUN`) | calibration figure (a) | 43.04 MPa; figure identical |
| `GCDP_calibration_cylinder_s002` | `01_uniaxial_compression/cylinder/setups/s002_…_epsF0032`, LEO5 8095207 | calibration figure (b), damage figure | 30.08 MPa; figures identical |
| `GCDP_calibration_tpb_s010` | `02_three_point_bending/notched_prism/setups/s010_notch5_line_epsF0032`, LEO5 7980004 | calibration figure (c), damage figure | 4.82 kN; figures identical |

3D pictures and videos need the run's EnSight output, which is not in git (repository rule 6); `results.heavy_data`
says where it is stored. Without it, `render_figure.py` uses the repository's `snapshot.vtm` (one frame, chosen by
`tools/export_snapshot.py`; for the edge breakout runs this is the movie cut, not the end of the analysis) and
`make_video.py` stops with the storage location. Set `results.path` to your local copy of `esExport.case`.
The optional `variant` key is appended to the output names (several runs of one case).
