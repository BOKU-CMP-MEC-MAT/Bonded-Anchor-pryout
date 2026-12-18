# eb-c1_100-s035 — C-section fixture, explicit, mass scaling x100, epsF 0.0032

Parent: eb-c1_100-s032

Parent eb-c1_100-s032 with the GCDP softening modulus epsF 0.0037 -> 0.0032 (`materials/gcdp_E1/v2_epsF0032`, calibrated to
the measured G_F = 95.3 N/m on the 3D bar, `tests/00_fracture_energy_bar` s006); nothing else changed. Makes the
C-section fixture use the same calibration as the plate setups, where 0.0032 lowered the peaks by about 5 % and
moved all three c1 closer to the experiment. Job script for VSC-5 (`job_vsc5.sh`, 16 cores, pinned image
`edelweissfe-51b34c04-74a65916-gcdp-cdp-vsc5.sif`).
