# uc-cylinder-s002 — explicit, random field + live AMR, epsF 0.0032

Parent: uc-cylinder-s001

Parent uc-cylinder-s001 with the GCDP softening modulus epsF 0.0037 -> 0.0032 (`materials/gcdp_E1/v2_epsF0032`,
calibrated to the measured G_F = 95.3 N/m on the 3D bar, `tests/00_fracture_energy_bar` s006); nothing else changed
in the deck. Gives the cylinder the same calibration as the recommended plate and C-section edge-breakout setups.
Job script for LEO5 (`job_leo5.sh`): pinned image `edelweissfe-804d3817-e992a3f4-gcdp-cdp.sif`, which contains the
AMR field-material fix (EdelweissFE PR #182), so the s001 hot-patch binds are dropped; 16 cores instead of 32 (the
2026-10-14 MUSICA thread test: 16 threads cost ~12 % speed at 64 % of the bill). Both the deck and the job script
keep the `SEED` placeholder: each run = these files with `SEED` -> <seed>. Seeds 1-5 as in s001; seed 3 first.
