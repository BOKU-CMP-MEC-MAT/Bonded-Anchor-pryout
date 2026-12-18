# GCDP model (Vienna, BOKU)

Input and result files of the GCDP analyses in the paper, in the layout every group uses (meeting 13, 16 Dec 2026).
`FE-GCDP-model/` holds the earlier model set-ups and will be deprecated.

## Code

- **Solver:** EdelweissFE, explicit (`NEDParallel`) unless stated in the deck. Concrete: the GCDP model of Marmot.
  Elements are quadratic (GC3D20R for concrete, C3D20R for steel and mortar).
- **Container image** of all runs: `edelweissfe-51b34c04-74a65916-gcdp-cdp` (EdelweissFE and Marmot commits in the name).
- **Run:** `edelweissfe test.inp` in `input/`; `input/job_*.sh` are the cluster scripts used (LEO4/LEO5, Univ.
  Innsbruck). The meshes are in `input/geometry/` and the deck includes them with relative paths.
- **Units:** mm, N, MPa, tonne, s.

## Files of one analysis

| file | content |
|---|---|
| `input/test.inp` | input deck (material parameters inline) |
| `input/setup.yaml`, `input/CHANGES.md` | parameters, parent set-up and changes |
| `input/geometry/` | meshes (`.inp`) and rigid supports (`.stl`) |
| `results/RF_loading.csv` | time, reaction force [N] of the modelled part (half / quarter model: not yet × 2 / × 4) |
| `results/U_loading.csv` | time, prescribed displacement [mm] |
| `results/CMOD.csv` | notched beam: time, CMOD [mm] |
| `results/snapshot.vtm` + `snapshot/` | 3D state at the last output step (VTK); field `damage` |
| `results/summary.yaml`, `run.yaml` | peak, outcome, job |
| `results/GCDP_BOKUVienna_*.csv` | standard kit curve (`u_mm,F_kN`, `strain_permille,stress_MPa` or `CMOD_mm,F_kN`) |
| `<case>.toml` | kit config; run the kit scripts on it from `shared/Plotting_and_video_kit` |

The full time series (EnSight, several GB per run) is in the BOKU archive; ask the coordinator.

## Analyses

| Story | Analysis | Set-up | Result | In the paper |
|---|---|---|---|---|
| 1, batch E1 | cube | `uc-cube-s001`, seed 3 | 43.0 MPa | Fig. 5 |
| 1 | cylinder | `uc-cylinder-s002`, seed 3 (job 8095207) | 30.1 MPa | Fig. 5 |
| 1 | notched beam | `tpb-s010` | 4.82 kN | Fig. 5 |
| 1 | edge c1 = 50 mm | `eb-c1_50-s022` | 15.56 kN | Table 13, Figs. 9–10 |
| 1 | edge c1 = 100 mm | `eb-c1_100-s035` | 40.08 kN | Table 13, Figs. 9–10 |
| 1 | edge c1 = 150 mm | `eb-c1_150-s019` | 68.68 kN | Table 13, Figs. 9–10 |
| 2, nominal C20/25 | cube | seeds 1–3 | 40.2 MPa (seed 3) | Fig. 11 |
| 2 | cylinder | seeds 1–3 | 27.3 MPa (seed 3) | Fig. 11 |
| 2 | notched beam | – | 4.81 kN | Fig. 11 |
| 2 | pryout hef = 70 mm | `po-hef70-s046`, jobs 8028115 + restart 8047498 | 116.8 kN | Table 17, Figs. 13–14 |

Pryout: `results/RF_loading.csv` and `U_loading.csv` join both jobs (the peak is in the first job); the files of each
job are in `results/<job>/`.

## Still missing

- **Story 1 cube:** input deck and 3D result (only the curves are here).
- **Story 2 cube, cylinder, notched beam:** input decks and 3D results (only the kit curves of Fig. 11 are here).
  The cylinder does not localise yet and is rerun.
- **Cylinder strain over 100 mm** (meeting 13): the curves here are platen to platen (`base_length = 300` in the
  config, file `..._PLATEN300.csv`); the shortening over the 100 mm base length at mid-height is still to be extracted.
